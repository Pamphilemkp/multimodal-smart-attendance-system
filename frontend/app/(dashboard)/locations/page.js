"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useSession } from "../../../components/Session";
import { Banner, Button, Field, Panel, SelectInput, TextInput } from "../../../components/ui";
import { api } from "../../../lib/api";
import { describeRequestError } from "../../../lib/clientErrors.mjs";

// One definition per level of University > Campus > Building > Floor > Room.
// `parent` names the field that links a row to the level above it.
const LEVELS = [
  { key: "universities", title: "Universities", singular: "university", url: "/api/v1/universities", fields: [["name", "Name"], ["code", "Code"]] },
  { key: "campuses", title: "Campuses", singular: "campus", url: "/api/v1/campuses", parent: ["university_id", "universities", "University", true], fields: [["name", "Name"], ["code", "Code"], ["address", "Address"]] },
  { key: "buildings", title: "Buildings", singular: "building", url: "/api/v1/buildings", parent: ["campus_id", "campuses", "Campus", false], fields: [["name", "Name"], ["code", "Code"]] },
  { key: "floors", title: "Floors", singular: "floor", url: "/api/v1/floors", parent: ["building_id", "buildings", "Building", true], fields: [["level", "Level (0 = ground)"], ["name", "Name"]], numeric: ["level"], noCode: true },
  { key: "rooms", title: "Rooms", singular: "room", url: "/api/v1/classrooms", parent: ["floor_id", "floors", "Floor", false], fields: [["name", "Name"], ["code", "Code"]] },
];

function Level({ level, data, reload, setMessage }) {
  const [editing, setEditing] = useState(null);
  const [form, setForm] = useState({});
  const [busy, setBusy] = useState(false);
  const rows = data[level.key] || [];
  const parentRows = level.parent ? data[level.parent[1]] || [] : [];

  function begin(row) {
    setEditing(row ? row.id : "new");
    setForm(row ? { ...row } : {});
  }

  async function save(event) {
    event.preventDefault();
    setBusy(true);
    setMessage(null);
    const body = {};
    for (const [name] of level.fields) {
      let value = form[name];
      if (level.numeric?.includes(name)) value = value === "" || value == null ? null : Number(value);
      else value = (value ?? "").toString();
      body[name] = value;
    }
    if (level.parent) {
      const [name] = level.parent;
      body[name] = form[name] === "" || form[name] == null ? null : Number(form[name]);
    }
    try {
      if (editing === "new") await api(level.url, { method: "POST", body });
      else await api(`${level.url}/${editing}`, { method: "PATCH", body });
      setEditing(null);
      setMessage({ kind: "success", text: `Saved ${level.singular}.` });
      await reload();
    } catch (error) {
      setMessage({ kind: "error", text: describeRequestError(error) });
    } finally {
      setBusy(false);
    }
  }

  async function toggle(row) {
    setMessage(null);
    try {
      await api(`${level.url}/${row.id}/${row.is_active ? "deactivate" : "activate"}`, { method: "POST", body: {} });
      setMessage({ kind: "success", text: `${row.is_active ? "Deactivated" : "Activated"} ${level.singular}.` });
      await reload();
    } catch (error) {
      setMessage({ kind: "error", text: describeRequestError(error) });
    }
  }

  const parentLabel = (row) => {
    if (!level.parent) return "";
    const found = parentRows.find((item) => item.id === row[level.parent[0]]);
    return found ? found.name : level.parent[3] ? "—" : "not linked";
  };

  return (
    <Panel
      title={level.title}
      action={<Button tone="quiet" onClick={() => begin(null)} data-testid={`add-${level.singular}`}>Add {level.singular}</Button>}
    >
      {editing !== null && (
        <form onSubmit={save} className="mb-3 grid gap-3 rounded-xl bg-slate-50 p-3 sm:grid-cols-2" data-testid={`form-${level.singular}`}>
          {level.parent && (
            <Field label={level.parent[2]}>
              <SelectInput
                value={form[level.parent[0]] ?? ""}
                onChange={(event) => setForm({ ...form, [level.parent[0]]: event.target.value })}
                aria-label={level.parent[2]}
              >
                <option value="">{level.parent[3] ? "Choose…" : "None"}</option>
                {parentRows.filter((item) => item.is_active || item.id === form[level.parent[0]]).map((item) => (
                  <option key={item.id} value={item.id}>{item.name}</option>
                ))}
              </SelectInput>
            </Field>
          )}
          {level.fields.map(([name, label]) => (
            <Field key={name} label={label}>
              <TextInput
                aria-label={label}
                value={form[name] ?? ""}
                type={level.numeric?.includes(name) ? "number" : "text"}
                onChange={(event) => setForm({ ...form, [name]: event.target.value })}
              />
            </Field>
          ))}
          <div className="flex gap-2 sm:col-span-2">
            <Button type="submit" disabled={busy}>Save</Button>
            <Button tone="quiet" onClick={() => setEditing(null)}>Cancel</Button>
          </div>
        </form>
      )}
      {rows.length === 0 ? (
        <p className="text-sm text-slate-500">None yet.</p>
      ) : (
        <ul className="divide-y divide-slate-100" data-testid={`list-${level.key}`}>
          {rows.map((row) => (
            <li key={row.id} className="flex flex-wrap items-center justify-between gap-2 py-2 text-sm">
              <div>
                <span className="font-medium text-slate-900">{level.key === "floors" ? `${row.level}: ${row.name}` : row.name}</span>
                {row.code ? <span className="ml-2 text-xs text-slate-500">{row.code}</span> : null}
                {level.parent ? <span className="ml-2 text-xs text-slate-500">in {parentLabel(row)}</span> : null}
                <span className={`ml-2 rounded-full px-2 py-0.5 text-xs ${row.is_active ? "bg-emerald-100 text-emerald-900" : "bg-slate-200 text-slate-700"}`}>
                  {row.is_active ? "Active" : "Inactive"}
                </span>
              </div>
              <div className="flex gap-2">
                <Button tone="quiet" onClick={() => begin(row)}>Edit</Button>
                <Button tone="quiet" onClick={() => toggle(row)}>{row.is_active ? "Deactivate" : "Activate"}</Button>
              </div>
            </li>
          ))}
        </ul>
      )}
    </Panel>
  );
}

export default function LocationsPage() {
  const user = useSession();
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [message, setMessage] = useState(null);

  const reload = useCallback(
    () =>
      Promise.all([
        api("/api/v1/universities"),
        api("/api/v1/campuses"),
        api("/api/v1/buildings"),
        api("/api/v1/floors"),
        api("/api/v1/classrooms?page_size=200"),
      ])
        .then(([universities, campuses, buildings, floors, rooms]) => {
          setError("");
          setData({ universities, campuses, buildings, floors, rooms: rooms.items });
        })
        .catch((err) => setError(describeRequestError(err))),
    [],
  );

  useEffect(() => {
    if (user.role === "administrator") reload();
  }, [user.role, reload]);

  const unlinked = useMemo(() => (data ? data.buildings.filter((b) => !b.campus_id).length + data.rooms.filter((r) => !r.floor_id).length : 0), [data]);

  if (user.role !== "administrator") return <Banner>Locations are managed by administrators.</Banner>;
  if (error) return <Banner>{error}</Banner>;
  if (!data) return <p className="text-sm text-slate-500">Loading…</p>;

  return (
    <div className="space-y-5" data-testid="locations">
      <div>
        <h1 className="text-2xl font-semibold text-slate-900">Locations</h1>
        <p className="text-sm text-slate-500">
          University → Campus → Building → Floor → Room → Device. A device is assigned to a room on the Devices page.
          Switch children off before their parent. Buildings and rooms that existed before campuses and floors were added still work; link them here when you are ready
          {unlinked ? ` (${unlinked} not linked yet)` : ""}.
        </p>
      </div>
      {message && <Banner kind={message.kind}>{message.text}</Banner>}
      {LEVELS.map((level) => (
        <Level key={level.key} level={level} data={data} reload={reload} setMessage={setMessage} />
      ))}
    </div>
  );
}
