"""M2a 的测试语料：驾驶舱场景文本。

这些不是随手编的句子。上游 ``rag_query_builder.py`` 的系统提示词要求
LLM 输出 "one concise English paragraph"、"60-140 words"、
"no markdown, no JSON, no lists"，并明确禁止直接出现字段名
（"Do not mention field names like 'emotion_score' literally"）。

因此本文件的样本刻意模仿那个输出形态 —— 用它去测文本塔，
才能反映真实检索时文本编码器实际会遇到的分布。
用人工编的 "calm piano music" 去测，测到的是 CLAP 的舒适区，不是我们的场景。

样本按 ``target_effect`` 分为两组。上游的词表只有 calm_down / refresh_up
（``response_models.py:9``），本质是唤醒度二分轴 —— 这正是音频模态
被引入的理由，也是文本塔必须能区分开的那条轴。
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class SceneText:
    """一条场景文本样本。

    ``target_effect`` 取值与上游一致：``calm_down`` / ``refresh_up``。
    ``note`` 用于人读，说明这条样本想覆盖什么情形。
    """

    scene_id: str
    target_effect: str
    text: str
    note: str


# --- calm_down：高压力 / 高唤醒 -> 需要降下来 ---------------------------

_CALM_DOWN: tuple[SceneText, ...] = (
    SceneText(
        scene_id="calm_01_traffic_jam",
        target_effect="calm_down",
        text=(
            "The driver has been crawling through dense city traffic for over "
            "an hour, brake lights stretching ahead without end. Their heart "
            "rate is elevated and their grip on the wheel has tightened. Rain "
            "streaks the windshield under grey late-afternoon light, and the "
            "wipers keep a restless rhythm. Frustration is building but the "
            "road demands continued attention. They need something steady and "
            "unhurried to settle their breathing, music that loosens the "
            "shoulders without pulling focus from the car ahead."
        ),
        note="典型高压场景：拥堵 + 雨 + 心率升高",
    ),
    SceneText(
        scene_id="calm_02_night_highway_fatigue",
        target_effect="calm_down",
        text=(
            "It is past eleven at night on a quiet stretch of highway. The "
            "driver has been at the wheel for three hours and tension has "
            "settled into their neck and jaw. Oncoming headlights sweep past "
            "at long intervals. The cabin is dim and cool. They are alert but "
            "wound tight, and want something spacious and slow moving to ease "
            "the tightness, warm enough to keep the long dark road from "
            "feeling lonely."
        ),
        note="夜间长途：疲劳但仍紧绷",
    ),
    SceneText(
        scene_id="calm_03_near_miss",
        target_effect="calm_down",
        text=(
            "A car cut across two lanes moments ago and the driver braked "
            "hard. Nothing was hit, but adrenaline is still moving through "
            "them and their pulse has not come down. Traffic around them has "
            "returned to normal speed on a bright weekday morning. They want "
            "something reassuring and low key to bring their breathing back "
            "to normal, nothing sudden or loud, nothing that startles."
        ),
        note="急性应激：惊吓后需要平复",
    ),
    SceneText(
        scene_id="calm_04_rush_hour_late",
        target_effect="calm_down",
        text=(
            "Running late for a meeting, the driver is stuck at a long light "
            "in stop and go morning traffic. They keep glancing at the clock. "
            "Their stress is clearly elevated and they have been drumming "
            "fingers on the wheel. The sky is overcast and the cabin feels "
            "close. They would benefit from something measured and grounding "
            "that takes the urgency out of the moment without making them "
            "drowsy."
        ),
        note="时间压力 + 拥堵",
    ),
    SceneText(
        scene_id="calm_05_storm_mountain",
        target_effect="calm_down",
        text=(
            "Heavy rain is falling on a narrow mountain road in the early "
            "evening. Visibility is poor and the driver is leaning forward, "
            "concentrating hard on the curves. Their body signals show rising "
            "tension and their speed has dropped well below normal. Conditions "
            "are demanding and safety comes first, so they need something "
            "quiet and steady that supports concentration rather than "
            "competing with it."
        ),
        note="不安全场景：需要低唤醒且不分散注意",
    ),
    SceneText(
        scene_id="calm_06_after_argument",
        target_effect="calm_down",
        text=(
            "The driver left home after a difficult conversation and is now on "
            "a suburban road in mild midday weather. Traffic is light and "
            "undemanding. Their mood reads as agitated and unsettled, heart "
            "rate somewhat raised, though the driving itself asks little of "
            "them. They want something gentle and consoling to let the "
            "argument lose its grip, warm rather than melancholy."
        ),
        note="情绪源于车外，但仍需降唤醒",
    ),
    SceneText(
        scene_id="calm_07_unfamiliar_city",
        target_effect="calm_down",
        text=(
            "Navigating an unfamiliar downtown at dusk, the driver is watching "
            "for street signs while cyclists and pedestrians move around the "
            "car. One way streets have already forced two wrong turns and the "
            "navigation voice keeps recalculating the route. Their stress is "
            "clearly up and their attention is fully occupied by the next "
            "junction. Traffic is moderate and the light is fading fast. They "
            "want something simple and even tempered sitting in the "
            "background, steady enough to take the edge off without ever "
            "demanding to be listened to."
        ),
        note="认知负荷高：音乐必须退居背景",
    ),
    SceneText(
        scene_id="calm_08_hospital_return",
        target_effect="calm_down",
        text=(
            "Driving home on a clear evening after a long hospital visit, the "
            "roads are open and the traffic is thin. Streetlights have just "
            "come on and the cabin is quiet. The driver is emotionally drained "
            "rather than physically tired, sitting heavy and subdued with "
            "little to say. There is no urgency to the drive and nothing about "
            "the road demands attention. They want something tender and slow "
            "moving that gives the feeling room to settle, warm company for "
            "the trip back without tipping into anything bleak."
        ),
        note="低唤醒但负性情绪：不能简单等同于'放松'",
    ),
)


# --- refresh_up：低唤醒 / 困倦 -> 需要提上来 ----------------------------

_REFRESH_UP: tuple[SceneText, ...] = (
    SceneText(
        scene_id="refresh_01_monotonous_highway",
        target_effect="refresh_up",
        text=(
            "Two hours into a flat stretch of motorway on a warm afternoon, "
            "the scenery has barely changed and traffic is sparse enough that "
            "whole minutes pass without another car. The alertness of the "
            "driver is drifting and their blink rate has slowed noticeably. "
            "The cabin is warm and the engine note is constant. The road is "
            "straight and undemanding, which is exactly the problem. They need "
            "something bright and rhythmically engaging to sharpen attention "
            "and push back against the creeping monotony of the drive."
        ),
        note="典型单调致困：最需要提唤醒的场景",
    ),
    SceneText(
        scene_id="refresh_02_early_morning_commute",
        target_effect="refresh_up",
        text=(
            "It is just after six in the morning and the driver set off before "
            "fully waking up. The sky is still pale and the roads are quiet. "
            "They feel sluggish and slow to react, reaching for coffee in the "
            "cup holder. The commute ahead is routine. They want something "
            "upbeat and forward moving to shake off the grogginess and start "
            "the day properly."
        ),
        note="晨间未清醒",
    ),
    SceneText(
        scene_id="refresh_03_post_lunch_dip",
        target_effect="refresh_up",
        text=(
            "Early afternoon after a heavy lunch, the driver is on a suburban "
            "arterial in bright sunshine with moderate traffic moving at a "
            "steady pace. They feel the familiar mid day dip settling in, "
            "eyelids heavy and concentration slipping between traffic lights. "
            "The sun through the windscreen is making it worse. Nothing about "
            "the road is difficult, so there is little to keep them engaged. "
            "They want something lively and energetic with a clear pulse to "
            "lift them out of the slump and back into the drive."
        ),
        note="餐后困倦",
    ),
    SceneText(
        scene_id="refresh_04_long_night_haul",
        target_effect="refresh_up",
        text=(
            "Two in the morning on an empty motorway, still ninety minutes "
            "from home with no services in sight. The driver has been on the "
            "road since evening and the fatigue is now serious rather than "
            "merely uncomfortable. Their reactions are noticeably slower, they "
            "have opened a window for cold air, and the lane markers have "
            "begun to blur together. This is a safety matter now. They need "
            "something driving and insistent with real forward momentum to "
            "hold their alertness until they can stop somewhere safely."
        ),
        note="深夜严重疲劳 —— 安全关键场景",
    ),
    SceneText(
        scene_id="refresh_05_start_of_road_trip",
        target_effect="refresh_up",
        text=(
            "The driver has just pulled onto the motorway at the start of a "
            "weekend road trip. The weather is clear and mild, the car is "
            "packed, and the mood in the cabin is good but still low key after "
            "an early start. Traffic is light and the drive ahead is long. "
            "They want something buoyant and optimistic to set the tone for "
            "the journey."
        ),
        note="正性情绪 + 需要提唤醒（与疲劳型区分）",
    ),
    SceneText(
        scene_id="refresh_06_rainy_grey_morning",
        target_effect="refresh_up",
        text=(
            "A grey drizzling morning on a familiar commuter route the driver "
            "has taken hundreds of times. Traffic moves steadily and the "
            "driving requires little conscious thought. The wipers work at "
            "their slowest setting and everything outside is the same washed "
            "out colour. The driver feels flat and unmotivated rather than "
            "genuinely tired, the weather and the routine pressing the mood "
            "down together. They want something warm and spirited to counter "
            "the greyness and bring some life back into the cabin."
        ),
        note="情绪低落而非困倦：与 refresh_03 的区别是成因不同",
    ),
    SceneText(
        scene_id="refresh_07_returning_from_late_shift",
        target_effect="refresh_up",
        text=(
            "Heading home just before midnight after a long shift, the roads "
            "are nearly empty and the streetlights pass in a steady rhythm "
            "that is almost hypnotic. The driver is tired but still has thirty "
            "minutes to go on a route they know well. They are not distressed "
            "or stressed, only thoroughly depleted, and the quiet is starting "
            "to work against them. They want something with a steady lift to "
            "it, enough momentum to keep them attentive through the last "
            "stretch without jarring them."
        ),
        note="疲劳但情绪平稳：不应被拉到过高唤醒",
    ),
    SceneText(
        scene_id="refresh_08_slow_country_road",
        target_effect="refresh_up",
        text=(
            "Late morning on a winding country road with almost no other cars, "
            "mild weather and green fields running away on both sides. The "
            "pace is unhurried and there is no schedule to keep. The driver is "
            "relaxed to the point of being under stimulated, attention "
            "drifting out to the scenery rather than the bends ahead. The "
            "curves deserve more focus than they are getting. They want "
            "something cheerful and rhythmic to bring their attention back to "
            "the road without breaking the good mood."
        ),
        note="低唤醒但愉悦：容易被误判为 calm_down",
    ),
)


SCENE_TEXTS: tuple[SceneText, ...] = _CALM_DOWN + _REFRESH_UP


def by_effect(target_effect: str) -> tuple[SceneText, ...]:
    """取出某一 target_effect 的全部样本。"""
    return tuple(item for item in SCENE_TEXTS if item.target_effect == target_effect)
