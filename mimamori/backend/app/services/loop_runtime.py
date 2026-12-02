"""Starts and stops the background loops, under the owner lease (Phase B, B1).

Extracted from the FastAPI lifespan because the loops are no longer tied to
process start: the owner lease decides when they run. A standby instance boots,
serves HTTP, and starts nothing; it promotes itself later if the lease frees up,
and a holder that loses the lease shuts them down again. Both directions are
just ``start`` and ``stop`` here.

``start`` is what must never run on a standby instance, because
``PlaybackObservationService.start`` calls ``close_stale_running_sessions`` --
an unconditional ``WHERE state = 'running'`` that would discard the real owner's
in-flight session. Keeping the only call site behind the lease is the whole
point of this class.
"""

from __future__ import annotations

import logging

from app.infra.settings import Settings, get_settings
from app.services.intervention.coordinator import (
    InterventionCoordinator,
    set_coordinator,
)
from app.services.intervention.executor import InterventionExecutor
from app.services.intervention.rerecommender import InterventionRerecommender
from app.services.music_recommender_client import MusicRecommenderClient
from app.services.playback_service import PlaybackService
from app.services.playback_observation.service import (
    PlaybackObservationService,
    build_default_service,
    set_observation_service,
)


logger = logging.getLogger(__name__)


class LoopRuntime:
    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        self._service: PlaybackObservationService | None = None
        self._coordinator: InterventionCoordinator | None = None

    @property
    def running(self) -> bool:
        return self._service is not None

    async def start(self) -> None:
        """Bring the loops up. Safe to call when they are already running."""

        if self._service is not None:
            return

        service = build_default_service(self._settings)
        set_observation_service(service)

        coordinator = None
        if self._settings.intervention_loop_enabled:
            executing = self._settings.intervention_execute_enabled
            # Built only when the loop will actually execute. Leaving it absent
            # in shadow mode is what makes shadow safe by construction: there
            # is no object present that could send a command by mistake.
            executor = (
                InterventionExecutor(
                    playback=PlaybackService(),
                    observation=service,
                )
                if executing
                else None
            )
            # Phase C. Built only alongside the executor: re-recommending is
            # pointless in shadow mode, where nothing acts on the queue, and
            # it would put a recommender round trip on a path that never
            # plays anything.
            rerecommender = (
                InterventionRerecommender(recommender=MusicRecommenderClient())
                if executing and self._settings.intervention_rerecommend_enabled
                else None
            )
            coordinator = InterventionCoordinator(
                executor=executor, rerecommender=rerecommender
            )
            set_coordinator(coordinator)
            service.attach_tick_observer(coordinator)
            logger.info(
                "intervention loop attached in %s mode; re-recommendation %s",
                "live (playback commands will be sent)" if executing else "shadow",
                "on" if rerecommender is not None else "off (Phase B fixed queue)",
            )
        try:
            await service.start()
        except Exception:
            # Observation must never block boot, and a failed start must not
            # leave the process-wide handles pointing at a dead service.
            logger.exception("failed to start playback observation")
            set_observation_service(None)
            set_coordinator(None)
            return

        self._service = service
        self._coordinator = coordinator

    async def stop(self) -> None:
        """Take the loops down. Safe to call when they are not running.

        Called both on shutdown and when the owner lease is lost, so it has to
        leave the process in a state ``start`` can cleanly resume from.
        """

        service, self._service = self._service, None
        self._coordinator = None
        if service is not None:
            try:
                await service.stop()
            except Exception:  # pragma: no cover - shutdown is best effort
                logger.exception("failed to stop playback observation cleanly")
        set_observation_service(None)
        set_coordinator(None)
