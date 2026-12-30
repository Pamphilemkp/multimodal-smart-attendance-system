// Browser end-to-end run against the REAL frontend and the REAL backend (throw-away database).
//
//   node e2e/run.mjs
//
// Needs: a built frontend (npm run build), the backend virtualenv, and the `playwright` package
// (npm i -D playwright, or set PLAYWRIGHT_MODULE to its path). Chromium runs with a fake camera
// device, so the page's real getUserMedia / canvas / upload path is exercised.
//
// Recognition is a SIMULATED test double (see backend/tools/e2e_server.py). This run proves the
// browser, proxy, API and database behaviour. It does not prove real face accuracy, and a fake
// camera is not a real webcam.
import { spawn } from "node:child_process";
import { createRequire } from "node:module";
import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const require = createRequire(import.meta.url);
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || "playwright");
const here = path.dirname(fileURLToPath(import.meta.url));
const frontendDir = path.resolve(here, "..");
const backendDir = path.resolve(frontendDir, "..", "backend");
const python = process.env.PYTHON || "python3";
const API_PORT = Number(process.env.E2E_API_PORT || 8100);
const WEB_PORT = Number(process.env.E2E_WEB_PORT || 3100);
const BASE = `http://localhost:${WEB_PORT}`;
const PASSWORD = "e2e-" + Math.random().toString(36).slice(2) + "-pw";
const ADMIN = "demo.admin@example.com";

const results = [];
async function step(name, fn) {
  try {
    await fn();
    results.push({ name, status: "PASS" });
    console.log(`PASS  ${name}`);
  } catch (error) {
    results.push({ name, status: "FAIL", detail: String(error?.message || error).split("\n")[0] });
    console.log(`FAIL  ${name}\n      ${String(error?.message || error).split("\n").slice(0, 3).join("\n      ")}`);
  }
}
function assert(condition, message) {
  if (!condition) throw new Error(message);
}

async function waitFor(url, label, ms = 90000) {
  const end = Date.now() + ms;
  while (Date.now() < end) {
    try {
      const response = await fetch(url);
      if (response.status < 500) return;
    } catch {}
    await new Promise((resolve) => setTimeout(resolve, 500));
  }
  throw new Error(`${label} did not start`);
}

const tmp = mkdtempSync(path.join(tmpdir(), "attendance-e2e-"));
const children = [];
function run(command, args, options) {
  const child = spawn(command, args, { stdio: ["ignore", "pipe", "pipe"], detached: true, ...options });
  child.stderr.on("data", (chunk) => process.env.E2E_VERBOSE && process.stderr.write(chunk));
  children.push(child);
  return child;
}

async function main() {
  run(python, ["-W", "ignore", "-m", "tools.e2e_server", "--port", String(API_PORT), "--db", path.join(tmp, "e2e.db")], {
    cwd: backendDir,
    env: { ...process.env, ENVIRONMENT: "test", E2E_ADMIN_PASSWORD: PASSWORD },
  });
  await waitFor(`http://127.0.0.1:${API_PORT}/api/v1/health`, "API");
  // next.config.mjs bakes the proxy target in at build time, so build for this run's API port.
  const webEnv = { ...process.env, API_PROXY_TARGET: `http://127.0.0.1:${API_PORT}`, NEXT_DIST_DIR: ".next-e2e" };
  await new Promise((resolve, reject) => {
    const build = spawn("npx", ["next", "build"], { cwd: frontendDir, env: webEnv, stdio: ["ignore", "ignore", "inherit"] });
    build.on("exit", (code) => (code === 0 ? resolve() : reject(new Error("next build failed"))));
  });
  run("npx", ["next", "start", "-p", String(WEB_PORT)], { cwd: frontendDir, env: webEnv });
  await waitFor(`${BASE}/login`, "frontend");

  const browser = await chromium.launch({ args: ["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream"] });
  const context = await browser.newContext({ permissions: ["camera"] });
  const page = await context.newPage();
  const shot = async (name) => {
    if (process.env.E2E_SCREENSHOTS) await page.screenshot({ path: path.join(process.env.E2E_SCREENSHOTS, `${name}.png`) });
  };
  const consoleErrors = [];
  page.on("pageerror", (error) => consoleErrors.push(String(error)));
  page.on("dialog", (dialog) => dialog.accept());

  const apiGet = async (url) => (await context.request.get(`${BASE}${url}`)).json();

  await step("Login: a wrong password is rejected with a readable error", async () => {
    await page.goto(`${BASE}/login`);
    await page.getByLabel("Email").fill(ADMIN);
    await page.getByLabel("Password").fill("definitely-wrong-password");
    await page.getByRole("button", { name: "Sign in" }).click();
    await page.getByText("Invalid email or password").waitFor({ timeout: 10000 });
  });
  await step("Login: administrator signs in and reaches the dashboard", async () => {
    await page.getByLabel("Password").fill(PASSWORD);
    await page.getByRole("button", { name: "Sign in" }).click();
    await page.waitForURL("**/overview");
    await page.getByRole("heading", { name: "Today" }).waitFor();
  });
  await step("Unauthenticated access is redirected to login", async () => {
    const guest = await browser.newContext();
    const guestPage = await guest.newPage();
    await guestPage.goto(`${BASE}/students`);
    await guestPage.waitForURL("**/login", { timeout: 15000 });
    await guest.close();
  });

  await step("Students: demo students are listed and search narrows them", async () => {
    await page.goto(`${BASE}/students`);
    await page.getByText("John Banda").waitFor();
    await page.getByPlaceholder("Search").fill("Banda");
    await page.getByRole("button", { name: "Search" }).click();
    await page.getByText("Mary Phiri").waitFor({ state: "detached", timeout: 10000 });
    assert(await page.getByText("John Banda").isVisible(), "John Banda should remain");
  });
  await step("Students: create a student, then a duplicate number and a duplicate email are rejected", async () => {
    await page.goto(`${BASE}/students`);
    const open = async () => {
      await page.getByRole("button", { name: "Add student" }).click();
    };
    const fill = async (number, first, email) => {
      await page.getByLabel("Student number").fill(number);
      await page.getByLabel("First name").fill(first);
      await page.getByLabel("Last name").fill("Tester");
      await page.getByLabel("Department").selectOption({ index: 1 });
      await page.getByLabel("Email").fill(email);
      await page.getByRole("button", { name: "Save" }).click();
    };
    await open();
    await fill("DEMO-E2E-1", "Edith", "edith.tester@example.com");
    await page.getByText("Student created.").waitFor();
    await open();
    await fill("DEMO-E2E-1", "Other", "other.tester@example.com");
    await page.getByText("Student number already exists").waitFor();
    await page.getByRole("button", { name: "Close" }).click();
    await open();
    await fill("DEMO-E2E-2", "Other", "EDITH.tester@example.com");
    await page.getByText("A student with this email already exists").waitFor();
    await page.getByRole("button", { name: "Close" }).click();
    const all = await apiGet("/api/v1/students?page_size=100");
    assert(all.total === 13, `expected 13 students, got ${all.total}`);
  });
  await step("Students: editing an existing student updates the same record", async () => {
    await page.goto(`${BASE}/students`);
    await page.getByPlaceholder("Search").fill("Edith");
    await page.getByRole("button", { name: "Search" }).click();
    await page.getByRole("link", { name: "Edith Tester" }).click();
    await page.getByLabel("First name").fill("Edith-Renamed");
    await page.getByRole("button", { name: "Save record" }).click();
    await page.getByText("Student record updated.").waitFor();
    const all = await apiGet("/api/v1/students?page_size=100");
    assert(all.total === 13, `edit must not add a row, total is ${all.total}`);
    assert(all.items.some((item) => item.first_name === "Edith-Renamed"), "the first name should have changed");
  });
  await step("RFID: assign a card on the student page and see it on the RFID page", async () => {
    await page.getByLabel("Card UID").fill("AB:CD-12 34");
    await page.getByRole("button", { name: "Assign card" }).click();
    await page.getByText("ABCD1234").first().waitFor({ timeout: 10000 });
    await page.goto(`${BASE}/rfid`);
    await page.getByText("ABCD1234").first().waitFor();
    await page.getByText("DE000001").first().waitFor();
  });
  await step("Students: one form registers a student with a card, a class and a course", async () => {
    await page.goto(`${BASE}/students`);
    await page.getByRole("button", { name: "Add student" }).click();
    await page.getByLabel("Student number").fill("DEMO-E2E-2");
    await page.getByLabel("First name").fill("Grace");
    await page.getByLabel("Last name").fill("Onestep");
    await page.getByLabel("Department").selectOption({ index: 1 });
    await page.getByLabel("RFID card UID").fill("E2E0AB11");
    const classSelect = page.locator("label", { hasText: "No class yet" }).locator("select");
    const courseSelect = page.locator("label", { hasText: "No course yet" }).locator("select");
    await classSelect.selectOption({ label: await classSelect.locator("option", { hasText: "DEMO-CE-1A" }).first().innerText() });
    await courseSelect.selectOption({ label: await courseSelect.locator("option", { hasText: "DEMO-CMPE111" }).first().innerText() });
    await page.getByRole("button", { name: "Save" }).click();
    await page.getByText(/Student created/).waitFor({ timeout: 15000 }).catch(async () => { throw new Error(`no success notice; page says: ${(await page.locator("main").innerText()).slice(0, 400)}`); });
    await page.getByText(/added to class, enrolled in course, card assigned/).waitFor({ timeout: 15000 }).catch(async () => { throw new Error(`page says: ${(await page.locator("body").innerText()).replace(/\s+/g, " ").slice(0, 700)}`); });
    const grace = (await apiGet("/api/v1/students?q=DEMO-E2E-2&page_size=5")).items[0];
    const placed = await apiGet(`/api/v1/enrollments?student_id=${grace.id}&active_only=true`);
    assert(placed.length === 1, `one active enrollment expected, found ${placed.length}`);
    await page.goto(`${BASE}/rfid`);
    await page.getByText("E2E0AB11").first().waitFor();
    assert((await page.getByRole("button", { name: "Assign", exact: true }).count()) === 0, "the RFID page must not carry a second assign form");
  });
  await step("Student page shows the saved photo preview, and the face panel explains what is kept", async () => {
    const john = (await apiGet("/api/v1/students?q=DEMO-2601&page_size=5")).items[0];
    await page.goto(`${BASE}/students/${john.id}`);
    const photo = page.getByAltText("Photo of John Banda").first();
    await photo.waitFor({ timeout: 15000 });
    await page.waitForFunction(() => [...document.images].some((img) => /face\/photo/.test(img.src) && img.complete && img.naturalWidth > 0), null, { timeout: 15000 });
    await page.getByText("Saved preview.").waitFor();
    await shot("student-page");
    await page.getByText("Active card:").first().scrollIntoViewIfNeeded();
    await shot("student-card-panel");
    const noPhoto = await context.request.get(`${BASE}/api/v1/students/${john.id}/face/photo`);
    assert(noPhoto.status() === 200 && /image\/jpeg/.test(noPhoto.headers()["content-type"]), "photo endpoint should serve a JPEG to a signed-in user");
    const anonymous = await (await browser.newContext()).request.get(`${BASE}/api/v1/students/${john.id}/face/photo`);
    assert(anonymous.status() === 401, `an anonymous request must be refused, got ${anonymous.status()}`);
  });
  await step("Academic structure, classes, devices and reports pages load demo data", async () => {
    await page.goto(`${BASE}/academics`);
    await page.getByText("DEMO Faculty of Engineering").first().waitFor();
    await page.goto(`${BASE}/devices`);
    await page.getByText("DEMO-SIM-A101").first().waitFor();
    await page.getByText("Simulation device").first().waitFor();
    await shot("devices-page");
    await page.goto(`${BASE}/teaching`);
    await page.getByRole("heading").first().waitFor();
    await page.goto(`${BASE}/reports`);
    await page.getByRole("heading").first().waitFor();
  });
  await step("Enrollment: a section transfer keeps the old enrollment as history", async () => {
    const enrollments = await apiGet("/api/v1/enrollments?active_only=false");
    const classes = await apiGet("/api/v1/school-classes?page_size=100");
    const target = classes.items.find((item) => item.code === "DEMO-CE-1B");
    const john = (await apiGet("/api/v1/students?q=DEMO-2605&page_size=5")).items[0];
    const row = enrollments.find((item) => item.student_id === john.id && item.is_active);
    const token = (await context.cookies()).find((item) => item.name === "csrf_token").value;
    const moved = await context.request.post(`${BASE}/api/v1/enrollments/${row.id}/transfer`, { data: { school_class_id: target.id }, headers: { "X-CSRF-Token": token } });
    assert(moved.status() === 200, `transfer status ${moved.status()}`);
    const after = await apiGet(`/api/v1/enrollments?student_id=${john.id}&active_only=false`);
    assert(after.some((item) => !item.is_active) && after.some((item) => item.is_active && item.school_class_id === target.id), "history and new enrollment expected");
    // Put the student back so the simulator section below has its original roster.
    const back = after.find((item) => item.is_active);
    const home = classes.items.find((item) => item.code === "DEMO-CE-1A");
    const restored = await context.request.post(`${BASE}/api/v1/enrollments/${back.id}/transfer`, { data: { school_class_id: home.id }, headers: { "X-CSRF-Token": token } });
    assert(restored.status() === 200, "transfer back failed");
  });
  await step("Diagnostics page reports real checks and never claims hardware is ready", async () => {
    await page.goto(`${BASE}/diagnostics`);
    await page.getByTestId("diagnostics").waitFor();
    await page.getByText("Database connection").waitFor();
    const text = await page.getByTestId("diagnostics").innerText();
    assert(/Physical terminals[\s\S]*WARN/i.test(text) || /WARN[\s\S]*Physical terminals/i.test(text), "physical terminals must not read OK");
    assert(!/api_key|password_hash|encrypted_embedding/i.test(text), "no secrets on the page");
  });

  await step("Locations: build University > Campus > Building > Floor > Room, and the order of deactivation is enforced", async () => {
    await page.goto(`${BASE}/locations`);
    await page.getByTestId("locations").waitFor();
    async function add(singular, fill) {
      await page.getByTestId(`add-${singular}`).click();
      const form = page.getByTestId(`form-${singular}`);
      await form.waitFor();
      await fill(form);
      await form.getByRole("button", { name: "Save" }).click();
      await form.waitFor({ state: "detached" });
    }
    await add("university", async (f) => { await f.getByLabel("Name").fill("E2E University"); await f.getByLabel("Code").fill("E2EU"); });
    await add("campus", async (f) => { await f.getByLabel("University").selectOption({ label: "E2E University" }); await f.getByLabel("Name").fill("E2E Campus"); await f.getByLabel("Code").fill("E2EC"); });
    await add("building", async (f) => { await f.getByLabel("Campus").selectOption({ label: "E2E Campus" }); await f.getByLabel("Name").fill("E2E Hall"); await f.getByLabel("Code").fill("E2EH"); });
    await add("floor", async (f) => { await f.getByLabel("Building").selectOption({ label: "E2E Hall" }); await f.getByLabel("Level (0 = ground)").fill("3"); await f.getByLabel("Name").fill("Third"); });
    await add("room", async (f) => { await f.getByLabel("Floor").selectOption({ index: 1 }); await f.getByLabel("Name").fill("E2E Room 301"); await f.getByLabel("Code").fill("E2E301"); });
    await page.getByTestId("list-rooms").getByText("E2E Room 301").waitFor();
    // The parent cannot be switched off while a child is still active.
    const uniRow = page.getByTestId("list-universities").locator("li", { hasText: "E2E University" });
    await uniRow.getByRole("button", { name: "Deactivate" }).click();
    await page.getByText("Deactivate this university's active campuses first").waitFor();
    // Edit a record.
    const campusRow = page.getByTestId("list-campuses").locator("li", { hasText: "E2E Campus" });
    await campusRow.getByRole("button", { name: "Edit" }).click();
    await page.getByTestId("form-campus").getByLabel("Address").fill("1 Test Road");
    await page.getByTestId("form-campus").getByRole("button", { name: "Save" }).click();
    await page.getByText("Saved campus.").waitFor();
    // Bottom-up deactivation works.
    for (const [list, text] of [["rooms", "E2E Room 301"], ["floors", "Third"], ["buildings", "E2E Hall"], ["campuses", "E2E Campus"], ["universities", "E2E University"]]) {
      const row = page.getByTestId(`list-${list}`).locator("li", { hasText: text });
      await row.getByRole("button", { name: "Deactivate" }).click();
      await row.getByText("Inactive").waitFor();
    }
  });

  // ---------------------------------------------------------------- simulator
  const resultBadge = () => page.locator("section", { hasText: "Result" }).last();
  async function openSimulator() {
    await page.goto(`${BASE}/dev/simulate`);
    await page.getByTestId("reader-dropzone").waitFor({ timeout: 20000 });
  }
  async function scanCard(uid) {
    // Drag the card onto the reader pad, like presenting it at the door.
    await page.locator(`[data-card-uid="${uid}"]`).dragTo(page.getByTestId("reader-dropzone"));
  }
  async function captureAndVerify() {
    // The camera opens by itself about 3 seconds after the scan and captures after its own 3-2-1 countdown.
    await page.getByRole("dialog", { name: "Face check" }).waitFor({ timeout: 20000 });
    await shot("camera-popup");
  }
  const attendanceTotal = async () => (await apiGet("/api/v1/attendance?page_size=100")).total;

  await step("Simulator: open a manual session for DEMO-CE-1A / CMPE111", async () => {
    await openSimulator();
    await page.getByRole("button", { name: "Lessons…" }).click();
    await page.getByLabel("Class code").selectOption({ label: (await page.getByLabel("Class code").locator("option", { hasText: "DEMO-CE-1A" }).first().innerText()) });
    await page.getByLabel("Course").selectOption({ label: (await page.getByLabel("Course").locator("option", { hasText: "DEMO-CMPE111" }).first().innerText()) });
    await page.getByLabel("Reason").fill("End to end browser test session");
    await page.getByRole("button", { name: "Open manual session" }).click();
    await page.getByText("Manual session opened").waitFor();
    await page.getByText("Students are not marked present.").waitFor();
    assert((await attendanceTotal()) === 0, "opening a session must not mark anyone present");
  });
  await step("Simulator: only simulation devices are offered, and the device is not shown as online", async () => {
    const options = await page.getByLabel("Simulation device in the room").locator("option").allInnerTexts();
    assert(options.some((text) => text.includes("DEMO-SIM-A101")), "simulation device should be listed");
    assert(!options.some((text) => text.includes("DEMO-HW-A101")), "physical device must not be offered");
    assert(!options.some((text) => /\bOnline\b/.test(text)), "a simulation device is never Online");
  });
  await step("Simulator: correct student, real card, fake camera -> attendance recorded", async () => {
    await scanCard("DE000001");
    await captureAndVerify();
    await page.getByText("FACE_VERIFIED").first().waitFor({ timeout: 15000 });
    await page.getByText("Attendance recorded").first().waitFor();
    await shot("simulator-verified");
    if (process.env.E2E_SCREENSHOTS) {
      const extra = await context.newPage();
      await extra.setViewportSize({ width: 1280, height: 720 });
      await extra.goto(`${BASE}/teaching`);
      await extra.getByText("Open now").first().waitFor();
      await extra.screenshot({ path: path.join(process.env.E2E_SCREENSHOTS, "teaching-open.png") });
      await extra.getByRole("button", { name: "Monitor" }).first().click();
      await extra.getByTestId("not-marked").waitFor({ timeout: 15000 });
      await extra.getByText("Not marked yet").waitFor();
      await extra.getByTestId("not-marked").scrollIntoViewIfNeeded();
      await extra.screenshot({ path: path.join(process.env.E2E_SCREENSHOTS, "monitor-not-marked.png") });
      await extra.close();
    }
    await page.setViewportSize({ width: 390, height: 800 });
    await shot("simulator-phone");
    await page.setViewportSize({ width: 1280, height: 720 });
    await page.getByText("Attendance was saved for the student on this card.").waitFor();
    assert((await attendanceTotal()) === 1, "exactly one attendance row expected");
  });
  await step("Simulator: a different enrolled face is rejected and creates no attendance", async () => {
    await scanCard("DE000002");
    await captureAndVerify();
    await page.getByText("FACE_MISMATCH").first().waitFor({ timeout: 15000 });
    await page.getByText("Face does not match").first().waitFor();
    await page.getByText("No attendance record was saved.").first().waitFor();
    assert((await attendanceTotal()) === 1, "attendance must still be 1");
  });
  await step("Simulator: a student with no enrolled face is rejected", async () => {
    await scanCard("DE000003");
    await captureAndVerify();
    await page.getByText("NO_FACE_TEMPLATE").first().waitFor({ timeout: 15000 });
    assert((await attendanceTotal()) === 1, "attendance must still be 1");
  });
  await step("Simulator: an unenrolled student is rejected and the page does NOT enroll them", async () => {
    const chipo = (await apiGet("/api/v1/students?q=DEMO-2612&page_size=5")).items[0];
    await scanCard("DE00000C");
    await page.getByText("STUDENT_NOT_ENROLLED").first().waitFor({ timeout: 15000 });
    await page.getByText("Student not enrolled").first().waitFor();
    await shot("simulator-not-enrolled");
    const after = await apiGet(`/api/v1/enrollments?student_id=${chipo.id}&active_only=false`);
    assert(after.length === 0, `the simulator must not create enrollments, found ${after.length}`);
    assert((await attendanceTotal()) === 1, "attendance must still be 1");
  });
  await step("Simulator: an unknown UID is rejected", async () => {
    await scanCard("FA11E001");
    await page.getByText("Unknown card").first().waitFor({ timeout: 15000 });
    await page.getByLabel("Search name, student ID or card UID").fill("DE0000FF");
    await page.getByRole("button", { name: "Scan UID DE0000FF" }).click();
    await page.getByText("STUDENT_NOT_FOUND").first().waitFor({ timeout: 15000 });
  });
  await step("Simulator: scanning the same student again is ALREADY_MARKED", async () => {
    await scanCard("DE000001");
    await page.getByText("ALREADY_MARKED").first().waitFor({ timeout: 15000 });
    assert((await attendanceTotal()) === 1, "attendance must still be 1");
  });
  await step("Device list: the simulation device is not marked online after all of that", async () => {
    const devices = await apiGet("/api/v1/devices?page_size=50");
    const sim = devices.items.find((item) => item.device_id === "DEMO-SIM-A101");
    assert(sim.online === false && sim.link_state === "simulation" && sim.last_seen_at === null, JSON.stringify({ online: sim.online, link: sim.link_state, seen: sim.last_seen_at }));
  });
  await step("Simulator: after the session is ended a scan is SESSION_CLOSED", async () => {
    await page.getByRole("button", { name: "Stop lesson" }).click();
    await page.getByText("Attendance session stopped.").waitFor();
    await scanCard("DE000001");
    await page.getByText("SESSION_CLOSED").first().waitFor({ timeout: 15000 });
    assert((await attendanceTotal()) === 1, "attendance must still be 1");
  });
  await step("Simulator: a stopped lesson can be reopened, then stays open until stopped", async () => {
    await page.getByRole("button", { name: "Reopen lesson" }).click();
    await page.getByText("Session reopened.").waitFor();
    await scanCard("DE000001");
    await page.getByText("ALREADY_MARKED").first().waitFor({ timeout: 15000 });
    await page.getByRole("button", { name: "Stop lesson" }).click();
    await page.getByText("Attendance session stopped.").waitFor();
  });
  await step("Attendance history lists the one verified record", async () => {
    await page.goto(`${BASE}/attendance`);
    // Physical and simulator records are kept apart: the default tab shows only the physical board.
    await page.getByText("No attendance from the physical board").waitFor({ timeout: 15000 });
    await page.getByRole("tab", { name: "Simulation" }).click();
    await page.getByText("John Banda").first().waitFor({ timeout: 15000 });
    await shot("attendance-page");
  });
  await step("Physical log: real-board taps are listed apart from the simulator, with student names or Unknown", async () => {
    await page.goto(`${BASE}/physical`);
    await page.getByRole("heading", { name: "Physical log" }).waitFor();
    await page.getByText("No physical taps for this filter yet").waitFor();
    const devices = await apiGet("/api/v1/devices?page_size=100");
    const hardware = devices.items.find((item) => item.device_id === "DEMO-HW-A101");
    assert(hardware, "demo physical device expected");
    const token = (await context.cookies()).find((item) => item.name === "csrf_token").value;
    const rotated = await context.request.post(`${BASE}/api/v1/devices/${hardware.id}/rotate-key`, { headers: { "X-CSRF-Token": token } });
    assert(rotated.status() === 200 || rotated.status() === 201, `rotate-key status ${rotated.status()}`);
    const key = (await rotated.json()).api_key;
    const headers = { "X-Device-Key": key };
    assert((await context.request.post(`${BASE}/api/v1/device/heartbeat`, { headers, data: { reader_link_age_s: -1, camera_ready: true, wifi_rssi: -58, uptime_s: 600, fw: "app-integrated-2" } })).status() === 200, "heartbeat failed");
    const send = (uid, id) => context.request.post(`${BASE}/api/v1/device/rfid/scans`, { headers, data: { device_id: "DEMO-HW-A101", event_id: id, card_uid: uid } });
    assert((await send("FFEE0001", "phys-unknown-1")).status() === 200, "unknown scan failed");
    assert((await send("DE000001", "phys-known-1")).status() === 200, "known scan failed");
    const before = await attendanceTotal();
    await page.getByRole("button", { name: "Refresh" }).click();
    await page.getByText("Unknown card").first().waitFor({ timeout: 15000 });
    await page.getByText("FFEE0001").first().waitFor();
    await page.getByText("John Banda").first().waitFor();
    await page.getByText("Partly ready").waitFor();
    await page.getByTestId("next-step").getByText("hears nothing from the Arduino").waitFor();
    await page.getByRole("heading", { name: "Arduino", exact: true }).waitFor();
    await page.getByRole("heading", { name: "ESP32", exact: true }).waitFor();
    await page.getByText("Every time you plug the device in").waitFor();
    assert((await apiGet("/api/v1/attendance?source=physical")).total === 0, "no physical attendance expected");
    assert((await apiGet("/api/v1/attendance?source=simulation")).total === before, "simulation rows must stay in the simulation tab");
    assert(!(await page.content()).includes(key), "the device key must never appear in the page");
    await shot("physical-page");
    if (process.env.E2E_SCREENSHOTS) {
      const phone = await context.newPage();
      await phone.setViewportSize({ width: 390, height: 844 });
      for (const [route, name] of [["/physical", "physical-phone"], ["/physical/setup", "physical-setup-phone"], ["/attendance", "attendance-phone"], ["/overview", "overview-phone"]]) {
        await phone.goto(`${BASE}${route}`);
        await phone.getByRole("heading").first().waitFor();
        await phone.waitForTimeout(600);
        const wide = await phone.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1);
        assert(!wide, `${route} scrolls sideways on a phone`);
        await phone.screenshot({ path: path.join(process.env.E2E_SCREENSHOTS, `${name}.png`), fullPage: route === "/physical" });
      }
      for (const [width, name] of [[768, "physical-tablet"], [1440, "physical-wide"]]) {
        await phone.setViewportSize({ width, height: 900 });
        await phone.goto(`${BASE}/physical`);
        await phone.getByRole("heading", { name: "Physical log" }).waitFor();
        await phone.waitForTimeout(600);
        const wide = await phone.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1);
        assert(!wide, `/physical scrolls sideways at ${width}px`);
        await phone.screenshot({ path: path.join(process.env.E2E_SCREENSHOTS, `${name}.png`), fullPage: true });
      }
      await phone.close();
    }
  });
  await step("Physical setup page and the lesson panel: wiring, both upload options, config lines, open and close a lesson", async () => {
    await page.goto(`${BASE}/physical/setup`);
    await page.getByRole("heading", { name: "Physical setup" }).waitFor();
    await page.getByTestId("where-am-i").waitFor({ timeout: 15000 });
    const config = page.locator("pre", { hasText: "DEVICE_ID" }).first();
    await config.waitFor();
    const configText = await config.textContent();
    assert(configText.includes('#define DEVICE_ID "DEMO-HW-A101"'), "config lines must carry the device id");
    assert(configText.includes("<the key shown once on the Devices page>"), "config lines must never contain a key");
    assert(/SERVER_BASE "http:\/\/[^"]+:\d+"/.test(configText) || configText.includes("<laptop-address>"), "SERVER_BASE line missing or has a trailing slash");
    await shot("physical-setup-top");
    await page.locator("#config").scrollIntoViewIfNeeded();
    await shot("physical-setup-config");
    await page.locator("#wiring").scrollIntoViewIfNeeded();
    await shot("physical-setup-wiring");
    await page.getByText("GPIO 1 (RX)").first().waitFor();
    await page.getByTestId("option-ide").waitFor();
    await page.getByRole("tab", { name: "PlatformIO (VS Code)" }).click();
    await page.getByTestId("option-pio").getByText("physical/esp32_platformio").first().waitFor();
    // Lesson panel on the physical log: open a lesson for the device's class, then close it.
    await page.goto(`${BASE}/physical`);
    const panel = page.getByTestId("lesson-panel").first();
    await panel.waitFor({ timeout: 15000 });
    await panel.getByRole("combobox").selectOption({ index: 1 });
    await panel.getByRole("button", { name: "Open a lesson now" }).click();
    await panel.getByText("Lesson opened").waitFor({ timeout: 15000 });
    await panel.getByRole("button", { name: "Close lesson" }).waitFor({ timeout: 15000 });
    await panel.getByRole("button", { name: "Close lesson" }).click();
    await panel.getByText("Lesson closed").waitFor({ timeout: 15000 });
    await shot("physical-setup-page");
    // The key window carries ready-to-paste config lines and the device id.
    await page.goto(`${BASE}/devices`);
    await page.getByRole("row", { name: /DEMO-HW-A101/ }).getByRole("button", { name: "Regenerate key" }).click();
    const lines = page.getByTestId("config-lines");
    await lines.waitFor({ timeout: 15000 });
    const text = await lines.textContent();
    await shot("device-key-window");
    assert(text.includes('#define DEVICE_ID "DEMO-HW-A101"') && text.includes("DEVICE_API_KEY"), "key window must show the config lines");
  });
  await step("Recent attempts in diagnostics include the rejected scans", async () => {
    await page.goto(`${BASE}/diagnostics`);
    await page.getByTestId("diagnostics").waitFor();
    await page.getByText("Recent rejected attempts").waitFor();
    await shot("diagnostics-page");
    const text = await page.getByTestId("diagnostics").innerText();
    assert(/STUDENT_NOT_ENROLLED/.test(text) && /FACE_MISMATCH/.test(text), "rejected attempts should be listed");
  });

  await step("Camera failure: with the camera permission denied the page says so and no attendance is created", async () => {
    const denied = await browser.newContext();
    const deniedPage = await denied.newPage();
    await deniedPage.addInitScript(() => {
      navigator.mediaDevices.getUserMedia = () => Promise.reject(Object.assign(new Error("denied"), { name: "NotAllowedError" }));
    });
    await deniedPage.goto(`${BASE}/login`);
    await deniedPage.getByLabel("Email").fill(ADMIN);
    await deniedPage.getByLabel("Password").fill(PASSWORD);
    await deniedPage.getByRole("button", { name: "Sign in" }).click();
    await deniedPage.waitForURL("**/overview");
    await deniedPage.goto(`${BASE}/dev/simulate`);
    await deniedPage.getByTestId("reader-dropzone").waitFor({ timeout: 20000 });
    await deniedPage.getByRole("button", { name: "Lessons…" }).click();
    await deniedPage.getByLabel("Class code").selectOption({ label: await deniedPage.getByLabel("Class code").locator("option", { hasText: "DEMO-CE-1A" }).first().innerText() });
    await deniedPage.getByLabel("Course").selectOption({ label: await deniedPage.getByLabel("Course").locator("option", { hasText: "DEMO-CMPE111" }).first().innerText() });
    await deniedPage.getByLabel("Reason").fill("Camera denied browser test session");
    await deniedPage.getByRole("button", { name: "Open manual session" }).click();
    await deniedPage.getByText("Manual session opened").waitFor();
    await deniedPage.locator('[data-card-uid="DE000004"]').dragTo(deniedPage.getByTestId("reader-dropzone"));
    await deniedPage.getByText("Camera permission was denied").waitFor({ timeout: 15000 });
    await denied.close();
    assert((await attendanceTotal()) === 1, "a camera failure must not create attendance");
  });

  await step("Activity list is paged", async () => {
    const audit = await apiGet("/api/v1/audit-logs?page_size=15");
    await page.goto(`${BASE}/activity`);
    if (audit.pages > 1) {
      await page.getByTestId("pager").first().waitFor({ timeout: 15000 });
      await page.getByRole("button", { name: "Next" }).first().click();
      await page.getByText(/Page 2 of/).waitFor({ timeout: 15000 });
    } else {
      throw new Error("expected more than one page of audit events after the earlier steps");
    }
  });
  await step("No uncaught page errors in the browser console", async () => {
    assert(consoleErrors.length === 0, consoleErrors.join(" | "));
  });
  await browser.close();
}

let failure = null;
try {
  await main();
} catch (error) {
  failure = error;
  console.log("RUN ERROR", error?.message || error);
} finally {
  for (const child of children) {
    try {
      process.kill(-child.pid, "SIGTERM"); // the whole process group, so npx does not leave next running
    } catch {}
  }
  rmSync(tmp, { recursive: true, force: true });
  rmSync(path.join(frontendDir, ".next-e2e"), { recursive: true, force: true });
}
const failed = results.filter((item) => item.status === "FAIL").length;
console.log(`\n${results.length - failed} passed, ${failed} failed${failure ? ", run aborted" : ""}`);
process.exit(failed || failure ? 1 : 0);
