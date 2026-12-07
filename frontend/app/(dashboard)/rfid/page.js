"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { api } from "../../../lib/api";
import { cardForm, rowsForSelect } from "../../../lib/editForms.mjs";
import { pageSlice } from "../../../lib/paging.mjs";
import { useSession } from "../../../components/Session";
import { Banner, Button, Empty, Field, Pager, TextInput } from "../../../components/ui";

export default function RfidPage() {
  const user = useSession();
  const admin = user.role === "administrator";
  const [rows, setRows] = useState(null);
  const [students, setStudents] = useState([]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [history, setHistory] = useState(null);
  const [editing, setEditing] = useState(null);
  const [historyPage, setHistoryPage] = useState(1);
  const [cardPage, setCardPage] = useState(1);

  async function load(wanted = cardPage) {
    const [cards, people] = await Promise.all([
      api(`/api/v1/rfid-cards?page_size=15&page=${wanted}`),
      api("/api/v1/students?page_size=200"),
    ]);
    setRows(cards);
    setCardPage(cards.page || wanted);
    setStudents(people.items);
  }

  useEffect(() => {
    Promise.all([
      api("/api/v1/rfid-cards?page_size=15"),
      api("/api/v1/students?page_size=200"),
    ])
      .then(([cards, people]) => {
        setRows(cards);
        setStudents(people.items);
      })
      .catch((err) => setError(err.message));
  }, []);

  async function deactivate(id) {
    if (!window.confirm("Deactivate this card? The UID stays on record so it cannot be issued twice until you edit it.")) return;
    try {
      await api(`/api/v1/rfid-cards/${id}/deactivate`, { method: "POST" });
      setNotice("Card deactivated.");
      await load();
    } catch (err) {
      setError(err.message);
    }
  }

  async function remove(card) {
    if (!window.confirm(`Delete card ${card.card_uid}? This removes the card when no verification session used it. Assignment history keeps the UID.`)) return;
    try {
      await api(`/api/v1/rfid-cards/${card.id}`, { method: "DELETE" });
      setNotice("Card deleted.");
      await load();
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-semibold">RFID cards</h1>
        <p className="text-sm text-slate-500">UIDs are trimmed, separators are removed, and letters are uppercased. Length is not fixed.</p>
      </div>
      <Banner kind="success">{notice}</Banner>
      <Banner>{error}</Banner>
      {admin && (
        <p className="rounded-xl border border-[#e6dfd2] bg-white px-4 py-3 text-sm text-slate-600">
          To give a student a card, open <Link href="/students" className="font-medium text-teal-800 underline">Students</Link> and either fill in the card when adding the student or use the RFID card panel on the student&apos;s page. This page lists, edits and deactivates cards.
        </p>
      )}
      {rows && rows.items.length === 0 && <Empty>No cards assigned yet.</Empty>}
      {rows && rows.items.length > 0 && (
        <div className="overflow-x-auto rounded-2xl border border-[#e6dfd2] bg-white">
          <table className="min-w-full text-sm">
            <thead className="bg-slate-50 text-left text-slate-500">
              <tr>
                <th className="px-3 py-2">UID</th>
                <th className="px-3 py-2">Student</th>
                <th className="px-3 py-2">Face</th>
                <th className="px-3 py-2">Status</th>
                <th className="px-3 py-2" />
              </tr>
            </thead>
            <tbody>
              {rows.items.map((card) => (
                <tr key={card.id} className="border-t border-slate-100">
                  <td className="px-3 py-2 font-mono" dir="ltr">{card.card_uid}</td>
                  <td className="px-3 py-2" dir="ltr">{card.student_number} · {card.student_name}</td>
                  <td className="px-3 py-2">{card.face_enrolled ? "Enrolled face" : "No enrolled face"}</td>
                  <td className="px-3 py-2">{card.is_active ? "Active" : "Inactive"}</td>
                  <td className="px-3 py-2 text-right space-x-3">
                    <button type="button" className="text-teal-800" onClick={() => api(`/api/v1/rfid-cards/${card.id}/history`).then((rows) => { setHistoryPage(1); setHistory(rows); }).catch((err) => setError(err.message))}>History</button>
                    {admin && <button type="button" className="text-teal-800" onClick={() => setEditing(cardForm(card))}>Edit</button>}
                    {admin && card.is_active && <button type="button" className="text-slate-600" onClick={() => deactivate(card.id)}>Deactivate</button>}
                    {admin && <button type="button" className="text-rose-700" onClick={() => remove(card)}>Delete</button>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {rows && <Pager page={rows.page} pages={rows.pages} total={rows.total} label="cards" onPage={(next) => load(next).catch((err) => setError(err.message))} />}
      {editing && (
        <form
          className="grid gap-3 rounded-2xl border border-[#e6dfd2] bg-white p-4 md:grid-cols-3"
          onSubmit={async (event) => {
            event.preventDefault();
            setError("");
            try {
              await api(`/api/v1/rfid-cards/${editing.id}`, {
                method: "PATCH",
                body: { student_id: Number(editing.student_id), card_uid: editing.card_uid, is_active: editing.is_active },
              });
              setEditing(null);
              setNotice("RFID card updated.");
              await load();
            } catch (err) {
              setError(err.message);
            }
          }}
        >
          <h2 className="md:col-span-3 font-semibold">Edit card</h2>
          <Field label="Card UID">
            <TextInput value={editing.card_uid} onChange={(event) => setEditing({ ...editing, card_uid: event.target.value })} required />
          </Field>
          <Field label="Student">
            <select className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" value={editing.student_id} onChange={(event) => setEditing({ ...editing, student_id: event.target.value })} required>
              {rowsForSelect(students, editing.student_id).map((student) => (
                <option key={student.id} value={student.id}>
                  {student._placeholder ? (editing.student_label || `Saved #${student.id}`) : `${student.student_number} · ${student.first_name} ${student.last_name}`}
                </option>
              ))}
            </select>
          </Field>
          <label className="flex items-end gap-2 text-sm">
            <input type="checkbox" checked={editing.is_active} onChange={(event) => setEditing({ ...editing, is_active: event.target.checked })} />
            Active
          </label>
          <div className="flex items-end gap-2">
            <Button type="submit">Save card</Button>
            <Button type="button" tone="quiet" onClick={() => setEditing(null)}>Cancel</Button>
          </div>
        </form>
      )}
      {history && (
        <section className="rounded-2xl border border-[#e6dfd2] bg-white p-4 text-sm">
          <div className="mb-2 flex items-center justify-between">
            <h2 className="font-semibold">Assignment history</h2>
            <button type="button" className="text-slate-500" onClick={() => setHistory(null)}>Close</button>
          </div>
          {history.length === 0 && <p className="text-slate-500">No history rows for this card yet. New assignments are recorded from now on.</p>}
          <ul className="space-y-1">
            {pageSlice(history, historyPage, 8).items.map((item) => (
              <li key={item.id}>{item.created_at?.replace("T", " ").slice(0, 19)} · {item.action} · UID {item.card_uid} · student {item.student_id ?? "—"}</li>
            ))}
          </ul>
          <Pager page={pageSlice(history, historyPage, 8).page} pages={pageSlice(history, historyPage, 8).pages} total={history.length} onPage={setHistoryPage} label="history rows" />
        </section>
      )}
    </div>
  );
}
