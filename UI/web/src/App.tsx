import { TopBar } from "./components/TopBar";
import { Cockpit } from "./pages/Cockpit";
import { Explainer } from "./pages/Explainer";
import { Operator } from "./pages/Operator";
import { useTheme } from "./theme";
import { useClockMs, useUiEvents } from "./useUiEvents";

type Route = "cockpit" | "explainer" | "operator" | "home";

function currentRoute(): Route {
  const path = window.location.pathname.replace(/\/+$/, "");
  if (path === "/cockpit") return "cockpit";
  if (path === "/explainer") return "explainer";
  if (path === "/operator") return "operator";
  return "home";
}

const TITLES: Record<Route, string | undefined> = {
  cockpit: undefined,
  explainer: "HOW IT WORKS",
  operator: "OPERATOR",
  home: undefined,
};

export function App() {
  const route = currentRoute();
  const { state, connection } = useUiEvents();
  const clockMs = useClockMs(state);
  const { theme, cycle } = useTheme();

  return (
    <div className={`app-shell route-${route}`}>
      <TopBar
        source={state.source}
        tension={state.tension}
        connection={connection}
        theme={theme}
        onCycleTheme={cycle}
        title={TITLES[route]}
        control={state.control}
      />
      {route === "cockpit" && <Cockpit state={state} clockMs={clockMs} />}
      {route === "explainer" && <Explainer state={state} clockMs={clockMs} />}
      {route === "operator" && <Operator state={state} />}
      {route === "home" && (
        <main className="home">
          <a className="panel home-link" href="/cockpit">
            <strong>車載画面</strong>
            <span>日常利用・展示会のメイン画面</span>
          </a>
          <a className="panel home-link" href="/explainer">
            <strong>解説画面</strong>
            <span>展示会の大型ディスプレイ用</span>
          </a>
          <a className="panel home-link" href="/operator">
            <strong>オペレーター</strong>
            <span>ライブ／リプレイの切り替え、サービスの状態</span>
          </a>
        </main>
      )}
    </div>
  );
}
