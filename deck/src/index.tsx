import { callable, definePlugin, routerHook } from "@decky/api";
import { ButtonItem, DropdownItem, Field, PanelSection, PanelSectionRow } from "@decky/ui";
import { FC, useEffect, useState } from "react";
import { FaSkull } from "react-icons/fa";
import { setSteamOverlay, SteamOverlay, steamOverlaySupported } from "./steamOverlay";

type Method = "off" | "steam" | "window";

const saveTest = callable<[], { ok: boolean; detail: string; python: string }>("save_test");
const setWindow = callable<[lines: string[]], string>("set_window");
const windowError = callable<[], string>("window_error");

const COMPONENT = "ErdcSteamOverlay";
// Kept outside the component: the sidebar is rebuilt each time it opens.
let method: Method = "off";
let boss = 12;

async function apply(): Promise<string> {
  const lines = ["Deaths: 143", `Margit, the Fell Omen: ${boss}`];
  setSteamOverlay(method === "steam" ? lines : []);
  return setWindow(method === "window" ? lines : []);
}

const Sidebar: FC = () => {
  const [selected, setSelected] = useState(method);
  const [count, setCount] = useState(boss);
  const [error, setError] = useState("");
  const [save, setSave] = useState("not tested yet");

  const update = () => apply().then(setError, (reason) => setError(String(reason)));
  useEffect(() => {
    windowError().then(setError, (reason) => setError(String(reason)));
  }, []);

  return (
    <>
      <PanelSection title="Overlay test">
        <PanelSectionRow>
          <DropdownItem
            label="Method"
            rgOptions={[
              { data: "off", label: "Off" },
              { data: "steam", label: "A: Steam UI" },
              { data: "window", label: "B: own window" },
            ]}
            selectedOption={selected}
            onChange={(option) => {
              method = option.data;
              setSelected(method);
              update();
            }}
          />
        </PanelSectionRow>
        <PanelSectionRow>
          <ButtonItem
            layout="below"
            onClick={() => {
              boss += 1;
              setCount(boss);
              update();
            }}
          >
            Boss count +1 (now {count})
          </ButtonItem>
        </PanelSectionRow>
        {!steamOverlaySupported && (
          <Field label="Method A" description="Not available: Steam's function was not found." />
        )}
        {error && <Field label="Error" description={error} />}
      </PanelSection>
      <PanelSection title="Save test">
        <PanelSectionRow>
          <ButtonItem
            layout="below"
            onClick={() => {
              setSave("reading...");
              saveTest().then(
                (result) => setSave(`${result.ok ? "OK" : "FAILED"}: ${result.detail} [Python ${result.python}]`),
                (reason) => setSave(`FAILED: ${reason}`),
              );
            }}
          >
            Read the save
          </ButtonItem>
        </PanelSectionRow>
        <Field label="Result" description={save} />
      </PanelSection>
    </>
  );
};

export default definePlugin(() => {
  routerHook.addGlobalComponent(COMPONENT, SteamOverlay);
  return {
    name: "Elden Ring Death Counter",
    icon: <FaSkull />,
    content: <Sidebar />,
    onDismount() {
      setSteamOverlay([]);
      routerHook.removeGlobalComponent(COMPONENT);
    },
  };
});
