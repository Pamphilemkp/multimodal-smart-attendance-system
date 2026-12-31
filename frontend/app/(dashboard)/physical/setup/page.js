"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { api } from "../../../../lib/api";
import { useSession } from "../../../../components/Session";
import WiringDiagram, { WIRES } from "../../../../components/WiringDiagram";
import { Banner, Button, PageHeader, Panel, Segmented, StatusPill } from "../../../../components/ui";

const TONE = { done: "ok", todo: "unknown", warn: "warn", fail: "fail" };
const WORD = { done: "Done", todo: "To do", warn: "Check", fail: "Problem" };

function Step({ id, number, title, state, children }) {
  return (
    <section id={id} className="scroll-mt-20 rounded-2xl border border-[#e6dfd2] bg-white p-4 shadow-sm sm:p-5" aria-labelledby={`${id}-title`}>
      <div className="mb-3 flex flex-wrap items-center gap-3">
        <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-teal-700 text-sm font-semibold text-white">{number}</span>
        <h2 id={`${id}-title`} className="mr-auto text-lg font-semibold text-slate-900">{title}</h2>
        <StatusPill tone={TONE[state] || "unknown"}>{WORD[state] || WORD.todo}</StatusPill>
      </div>
      <div className="min-w-0 space-y-3 text-sm text-slate-700 [overflow-wrap:anywhere]">{children}</div>
    </section>
  );
}

function Code({ children }) {
  return <code className="rounded bg-slate-100 px-1.5 py-0.5 text-[13px] text-slate-900 [overflow-wrap:anywhere]" dir="ltr">{children}</code>;
}

function Steps({ items }) {
  return (
    <ol className="list-decimal space-y-1.5 pl-5">
      {items.map((item, index) => <li key={index}>{item}</li>)}
    </ol>
  );
}

function CopyBlock({ text, label = "Copy" }) {
  const [done, setDone] = useState(false);
  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      setDone(true);
      setTimeout(() => setDone(false), 1500);
    } catch {
      setDone(false);
    }
  }
  return (
    <div className="relative">
      <pre className="overflow-auto rounded-xl bg-slate-950 p-3 pr-20 text-xs leading-relaxed text-teal-100" dir="ltr">{text}</pre>
      <button type="button" onClick={copy} className="absolute right-2 top-2 rounded-lg bg-white/10 px-2.5 py-1 text-xs font-medium text-white hover:bg-white/20">{done ? "Copied" : label}</button>
    </div>
  );
}

const UNO_WIRING = [
  ["RC522 card reader", "SDA / SS", "D10"], ["RC522 card reader", "SCK", "D13"], ["RC522 card reader", "MOSI", "D11"], ["RC522 card reader", "MISO", "D12"],
  ["RC522 card reader", "RST", "D9"], ["RC522 card reader", "IRQ", "not connected"], ["RC522 card reader", "3.3V / GND", "3.3V / GND (never 5 V)"],
  ["LCD with I2C", "SDA / SCL", "A4 / A5"], ["LCD with I2C", "VCC / GND", "5V / GND"],
  ["Ultrasonic HC-SR04", "TRIG / ECHO", "D6 / D7"], ["Ultrasonic HC-SR04", "VCC / GND", "5V / GND"],
  ["Buzzer", "+ / -", "D5 / GND"],
];

const IDE_SETTINGS = [
  ["Board", "ESP32S3 Dev Module"],
  ["Partition Scheme", "Huge APP (3MB No OTA/1MB SPIFFS)"],
  ["PSRAM", "Disabled (the safe choice that works on every module)"],
  ["USB CDC On Boot", "Disabled (Enabled only if the Serial Monitor stays empty)"],
  ["Upload Speed", "460800"],
  ["Port", "the COM port that appears when you plug the ESP32 in"],
];

export default function PhysicalSetupPage() {
  const user = useSession();
  const admin = user.role === "administrator";
  const [info, setInfo] = useState(null);
  const [infoError, setInfoError] = useState("");
  const [ready, setReady] = useState(null);
  const [error, setError] = useState("");
  const [option, setOption] = useState("ide");
  const [deviceId, setDeviceId] = useState("");

  useEffect(() => {
    let stop = false;
    async function load() {
      try {
        const data = await api("/api/v1/physical/readiness");
        if (!stop) setReady(data.devices);
      } catch (err) {
        if (!stop) setError(err.message);
      }
      if (admin) {
        try {
          const data = await api("/api/v1/physical/setup-info");
          if (!stop) setInfo(data);
        } catch (err) {
          if (!stop) setInfoError(err.message);
        }
      }
    }
    load();
    const timer = setInterval(load, 5000);
    return () => {
      stop = true;
      clearInterval(timer);
    };
  }, [admin]);

  const device = useMemo(() => (ready || []).find((item) => item.device_id === deviceId) || (ready || [])[0] || null, [ready, deviceId]);
  const check = (group, key) => device?.[group]?.checks.find((item) => item.key === key)?.state || "unknown";

  const states = {
    device: device ? "done" : "todo",
    config: !device ? "todo" : check("esp32", "board") === "ok" ? "done" : "todo",
    wiring: !device ? "todo" : check("arduino", "link") === "ok" ? "done" : check("arduino", "link") === "fail" ? "fail" : "todo",
    upload: !device ? "todo" : check("esp32", "board") === "ok" && check("esp32", "camera") !== "fail" ? "done" : check("esp32", "camera") === "fail" ? "fail" : "todo",
    power: !device ? "todo" : device.ready_to_communicate ? "done" : "todo",
    lesson: !device ? "todo" : device.open_sessions.length > 0 ? "done" : "todo",
  };
  const order = ["device", "config", "upload", "wiring", "power", "lesson"];
  const next = order.find((key) => states[key] !== "done");
  const labels = { device: "Step 1, create the device", config: "Step 2, fill config.h", upload: "Step 3, upload the programs", wiring: "Step 4, wire the boards", power: "Step 5, power on", lesson: "Step 6, open a lesson" };

  const chosenId = device?.device_id || "classroom-node-01";
  const serverBase = info?.server_base || "http://<laptop-address>:8000";
  const configText = [
    '#define WIFI_SSID "<your Wi-Fi name>"          // 2.4 GHz network, same one as the laptop',
    '#define WIFI_PASSWORD "<your Wi-Fi password>"',
    `#define DEVICE_ID "${chosenId}"`,
    '#define DEVICE_API_KEY "<the key shown once on the Devices page>"',
    `#define SERVER_BASE "${serverBase}"`,
    "#define ALLOW_INSECURE_HTTP 1                  // bench test on your own network only",
  ].join("\n");

  return (
    <div className="space-y-5">
      <PageHeader
        title="Physical setup"
        subtitle="Everything to connect the Arduino reader and the ESP32 camera board to this dashboard, in order. The status of each step updates by itself."
        actions={<Link href="/physical" className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-800 hover:bg-slate-50">Open the physical log</Link>}
      />
      <Banner>{error}</Banner>

      {ready && (
        <div className="rounded-2xl border border-teal-200 bg-teal-50/70 p-4 text-sm text-teal-950" data-testid="where-am-i">
          {next ? (
            <>
              <p className="font-semibold">You are here: {labels[next]}</p>
              {device?.next_step && <p className="mt-1">{device.next_step}</p>}
              <p className="mt-2"><a className="font-medium text-teal-800 underline" href={`#${next}`}>Jump to that step</a></p>
            </>
          ) : (
            <p className="font-semibold">Everything is set up: the boards talk and a lesson is open. Tap a registered card.</p>
          )}
        </div>
      )}

      <Step id="option" number={0} title="Pick what to try" state="done">
        <p>All board code is in the <Code>physical</Code> folder of the project. Try either ESP32 version, they behave the same:</p>
        <div className="grid gap-3 md:grid-cols-3">
          <div className="rounded-xl border border-slate-200 p-3"><p className="font-semibold text-slate-900">Arduino (reader)</p><p className="mt-1"><Code>physical/uno_reader</Code></p><p className="mt-1 text-slate-600">Arduino IDE. Needed for both options.</p></div>
          <div className="rounded-xl border border-slate-200 p-3"><p className="font-semibold text-slate-900">ESP32 with Arduino IDE</p><p className="mt-1"><Code>physical/esp32_arduino_ide</Code></p><p className="mt-1 text-slate-600">Same program, opens in Arduino IDE.</p></div>
          <div className="rounded-xl border border-slate-200 p-3"><p className="font-semibold text-slate-900">ESP32 with PlatformIO</p><p className="mt-1"><Code>physical/esp32_platformio</Code></p><p className="mt-1 text-slate-600">VS Code + PlatformIO, fixed library versions.</p></div>
        </div>
      </Step>

      <Step id="device" number={1} title="Create the device and copy its key" state={states.device}>
        <Steps items={[
          <>Open <Link className="text-teal-800 underline" href="/devices">Devices</Link>. Fill <b>Device ID</b> (your choice, letters, digits, dash, for example <Code>classroom-node-01</Code>), <b>Mode: Physical device</b> and the <b>class</b>. Save.</>,
          <>A window shows the <b>key once</b>, with the lines to paste into <Code>config.h</Code>. Copy them now. If you lose the key, use <b>Regenerate key</b> on the Devices page.</>,
        ]} />
        {ready && ready.length > 0 && (
          <p>Devices found: {ready.map((item) => item.device_id).join(", ")}.
            {ready.length > 1 && (
              <> Use <select className="ml-1 rounded-lg border border-slate-300 px-2 py-1 text-sm" value={device?.device_id || ""} onChange={(event) => setDeviceId(event.target.value)}>
                {ready.map((item) => <option key={item.device_id} value={item.device_id}>{item.device_id}</option>)}
              </select></>
            )}
          </p>
        )}
      </Step>

      <Step id="config" number={2} title="Put the settings in config.h" state={states.config}>
        <p>Copy <Code>config.example.h</Code> to a new file named <Code>config.h</Code> (same folder rule as below), then set these lines. This is already filled with your device id and your laptop address:</p>
        <CopyBlock text={configText} />
        {info && (
          <div className={`rounded-xl border px-3 py-2 ${info.listening_on_lan ? "border-emerald-200 bg-emerald-50 text-emerald-900" : "border-rose-200 bg-rose-50 text-rose-900"}`}>
            <p><b>Laptop address:</b> <Code>{info.primary || "not found"}</Code>{info.addresses.length > 1 ? ` (others: ${info.addresses.slice(1).join(", ")})` : ""}</p>
            <p className="mt-1">{info.note}</p>
            <p className="mt-1 text-xs">{info.firewall}</p>
          </div>
        )}
        {!admin && <p className="text-slate-500">Only an administrator sees the laptop address.</p>}
        {infoError && <p className="text-rose-700">{infoError}</p>}
        <ul className="list-disc space-y-1 pl-5 text-slate-600">
          <li>No slash at the end of <Code>SERVER_BASE</Code>. The ESP32 and the laptop must be on the same Wi-Fi.</li>
          <li><Code>DEVICE_ID</Code> must be exactly the Device ID in the dashboard.</li>
          <li>Never paste the Wi-Fi password or the key into a chat or a photo.</li>
        </ul>
      </Step>

      <Step id="upload" number={3} title="Upload the programs" state={states.upload}>
        <p><b>First the Arduino</b> (Arduino IDE): open <Code>physical/uno_reader/uno_reader.ino</Code>. Board <b>Arduino Uno</b>, its COM port. Check <Code>BENCH_FAKE_ESP32 0</Code> (1 is only for testing the reader without the ESP32), <Code>LCD_COLS 20</Code>, <Code>LCD_ROWS 4</Code>. Click Upload.</p>
        <p><b>Then the ESP32.</b> Choose your version:</p>
        <Segmented label="ESP32 version" value={option} onChange={setOption} options={[{ value: "ide", label: "Arduino IDE" }, { value: "pio", label: "PlatformIO (VS Code)" }]} />
        {option === "ide" ? (
          <div className="space-y-3" data-testid="option-ide">
            <Steps items={[
              <>Arduino IDE, <b>Tools &gt; Board &gt; Boards Manager</b>: install <b>esp32 by Espressif Systems</b>, version <b>2.0.17</b> (pick it in the version list).</>,
              <>Open <Code>physical/esp32_arduino_ide/esp32_arduino_ide.ino</Code>. In that folder copy <Code>config.example.h</Code>, rename the copy <Code>config.h</Code>, edit it (step 2), then close and reopen the sketch so <Code>config.h</Code> shows as a tab.</>,
              <>Set the <b>Tools</b> menu as in the table below, then click <b>Upload</b> (the arrow).</>,
              <>If the upload does not start: hold <b>BOOT</b>, press <b>RST</b>, release <b>BOOT</b>, upload again.</>,
              <>Open <b>Tools &gt; Serial Monitor</b>, 115200 baud. Press RST on the board to see the start-up lines.</>,
            ]} />
            <div className="overflow-hidden rounded-xl border border-slate-200">
              <table className="w-full text-left text-sm">
                <tbody>{IDE_SETTINGS.map(([name, value]) => (<tr key={name} className="border-b border-slate-100 last:border-0"><th className="w-40 bg-slate-50 px-3 py-2 font-medium text-slate-800">{name}</th><td className="px-3 py-2">{value}</td></tr>))}</tbody>
              </table>
            </div>
          </div>
        ) : (
          <div className="space-y-3" data-testid="option-pio">
            <Steps items={[
              <>VS Code: install the extension <b>PlatformIO IDE</b>, restart VS Code (first build downloads the tools).</>,
              <><b>File &gt; Open Folder</b> and choose <Code>physical/esp32_platformio</Code>.</>,
              <>In its <Code>include</Code> folder copy <Code>config.example.h</Code> to <Code>config.h</Code> and edit it (step 2).</>,
              <>Bottom bar: environment <b>app</b>. Click the arrow (Upload). If it does not start: hold BOOT, press RST, release BOOT.</>,
              <>Click the plug icon (Serial Monitor), 115200 baud.</>,
            ]} />
            <p className="text-slate-600">Environments: <Code>app</Code> (default, no PSRAM, works everywhere), <Code>app_psram_opi</Code> (module shield says R8), <Code>app_psram_quad</Code> (R2), <Code>link_test</Code> (wire finder). A wrong PSRAM choice makes the board restart repeatedly: go back to <Code>app</Code>.</p>
          </div>
        )}
        <p>What the ESP32 Serial Monitor should show after reset: the settings block (network, server, device id, <i>Device key: set</i>), then a <Code>Status | wifi=OK server=OK camera=OK arduino=OK</Code> line every 10 seconds.</p>
      </Step>

      <Step id="wiring" number={4} title="Wire the two boards" state={states.wiring}>
        <p>Power everything <b>off</b> while wiring. The ESP32 uses 3.3 V, the Arduino 5 V, so the signals must go through the level converter.</p>
        <WiringDiagram />
        <div className="overflow-x-auto rounded-xl border border-slate-200">
          <table className="w-full min-w-[34rem] text-left text-sm">
            <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500"><tr><th className="px-3 py-2">From</th><th className="px-3 py-2">Through</th><th className="px-3 py-2">To</th><th className="px-3 py-2">Why</th></tr></thead>
            <tbody>{WIRES.map((wire) => (
              <tr key={wire.id} className="border-t border-slate-100">
                <td className="px-3 py-2 font-medium"><span className="mr-2 inline-block h-2.5 w-2.5 rounded-full align-middle" style={{ background: wire.color }} />{wire.label}</td>
                <td className="px-3 py-2">{wire.via || "direct"}</td>
                <td className="px-3 py-2 font-medium">{wire.to}</td>
                <td className="px-3 py-2 text-slate-600">{wire.note}</td>
              </tr>
            ))}</tbody>
          </table>
        </div>
        <h3 className="pt-2 text-base font-semibold text-slate-900">Everything else on the Arduino</h3>
        <div className="overflow-x-auto rounded-xl border border-slate-200" data-testid="uno-wiring">
          <table className="w-full min-w-[30rem] text-left text-sm">
            <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500"><tr><th className="px-3 py-2">Part</th><th className="px-3 py-2">Part pin</th><th className="px-3 py-2">Arduino Uno</th></tr></thead>
            <tbody>{UNO_WIRING.map(([part, pin, uno]) => (
              <tr key={`${part}-${pin}`} className="border-t border-slate-100"><td className="px-3 py-2 font-medium">{part}</td><td className="px-3 py-2">{pin}</td><td className="px-3 py-2 font-medium">{uno}</td></tr>
            ))}</tbody>
          </table>
        </div>
        <p className="text-slate-600">The ESP32-S3 is powered by <b>its own USB-C cable</b> (the same cable can be used to upload from the computer). The Arduino is powered by its own USB cable. Both stay plugged in during use.</p>
        <ul className="list-disc space-y-1 pl-5 text-slate-600">
          <li>TX goes to RX, never TX to TX. Use the pins printed <b>IO1</b> and <b>IO2</b> on the ESP32, not the ones labelled RX/TX.</li>
          <li>The converter needs <b>both</b> supplies (5 V on HV and 3.3 V on LV) and all grounds joined.</li>
          <li>Not sure which GPIO your wire is on? Run the <b>wire test</b>: upload <Code>physical/link_test/uno_link_test</Code> to the Arduino and the link test to the ESP32 (<Code>link_test</Code> environment, or <Code>physical/link_test/esp32_link_test</Code> in Arduino IDE). It prints the pin it hears.</li>
        </ul>
      </Step>

      <Step id="power" number={5} title="Power on, in this order" state={states.power}>
        <Steps items={[
          <>Server running with <Code>--host 0.0.0.0</Code>. Laptop and ESP32 on the same Wi-Fi.</>,
          <>Power the <b>Arduino</b>. LCD: <i>Attendance Ready</i>.</>,
          <>Power the <b>ESP32</b>, wait about 30 seconds.</>,
          <>LCD rows 3 and 4 show <Code>ESP32:OK WiFi:OK</Code> and <Code>Server:OK Camera:OK</Code>. <Code>NO</Code> = failed, <Code>--</Code> = not known yet.</>,
          <>Open the <Link className="text-teal-800 underline" href="/physical">Physical log</Link>: the Arduino, ESP32 and Server cards turn green and say what to do next.</>,
        ]} />
        <p>Without any boards you can still test the server side with <Code>physical/tools/fake_board.py</Code> (see <Code>physical/README.md</Code>).</p>
      </Step>

      <Step id="lesson" number={6} title="Open a lesson and tap a card" state={states.lesson}>
        <Steps items={[
          <>On the <Link className="text-teal-800 underline" href="/physical">Physical log</Link>, in the device card, click <b>Open a lesson now</b>, choose the course, confirm. (Or use My classes.)</>,
          <>The student needs an assigned card (Students &gt; the student &gt; RFID card), an enrolled face and consent.</>,
          <>Tap the card, look at the camera. The tap appears in the physical log and the student leaves the &ldquo;Not marked yet&rdquo; list of the lesson monitor.</>,
        ]} />
        <div className="flex flex-wrap gap-2">
          <Link href="/physical" className="rounded-xl bg-teal-700 px-4 py-2 text-sm font-medium text-white hover:bg-teal-800">Go to the physical log</Link>
          <Link href="/teaching" className="rounded-xl border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-800 hover:bg-slate-50">My classes</Link>
        </div>
      </Step>
    </div>
  );
}
