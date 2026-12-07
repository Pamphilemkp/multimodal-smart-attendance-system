"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { api } from "../../../lib/api";
import { placeStudent } from "../../../lib/registration.mjs";
import { useSession } from "../../../components/Session";
import { Avatar, Banner, Button, Empty, Field, Modal, SelectInput, TextInput } from "../../../components/ui";

const EMPTY = { student_number: "", first_name: "", last_name: "", department_id: "", program_id: "", email: "", card_uid: "", school_class_id: "", course_id: "" };

export default function StudentsPage() {
  const user = useSession();
  const [query, setQuery] = useState("");
  const [rows, setRows] = useState(null);
  const [departments, setDepartments] = useState([]);
  const [programs, setPrograms] = useState([]);
  const [classes, setClasses] = useState([]);
  const [courses, setCourses] = useState([]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState(EMPTY);
  const [page, setPage] = useState(1);
  const admin = user.role === "administrator";

  async function load(q = query, wanted = page) {
    setError("");
    try {
      const data = await api(`/api/v1/students?q=${encodeURIComponent(q)}&page_size=50&page=${wanted}`);
      setRows(data);
      setPage(data.page || wanted);
    } catch (err) {
      setError(err.message);
    }
  }

  useEffect(() => {
    api("/api/v1/students?q=&page_size=50")
      .then(setRows)
      .catch((err) => setError(err.message));
  }, []);

  useEffect(() => {
    if (!open || !admin) return undefined;
    Promise.all([
      api("/api/v1/departments?is_active=true"),
      api("/api/v1/programs?is_active=true"),
      api("/api/v1/school-classes?page_size=200"),
      api("/api/v1/courses?page_size=200"),
    ])
      .then(([departmentRows, programRows, classPage, coursePage]) => {
        setDepartments(departmentRows);
        setPrograms(programRows);
        setClasses((classPage.items || []).filter((item) => item.is_active !== false));
        setCourses((coursePage.items || []).filter((item) => item.is_active !== false));
      })
      .catch((err) => setError(err.message));
    return undefined;
  }, [open, admin]);

  async function create(event) {
    event.preventDefault();
    setError("");
    try {
      const created = await api("/api/v1/students", {
        method: "POST",
        body: {
          student_number: form.student_number,
          first_name: form.first_name,
          last_name: form.last_name,
          email: form.email,
          department_id: form.department_id ? Number(form.department_id) : null,
          program_id: form.program_id ? Number(form.program_id) : null,
        },
      });
      const extras = { classId: form.school_class_id, courseId: form.course_id, cardUid: form.card_uid };
      let message = "Student created.";
      let followUpError = "";
      try {
        const done = await placeStudent(api, created.id, extras);
        if (done.length) message = `Student created: ${done.join(", ")}.`;
      } catch (err) {
        followUpError = `The student was created, but one step failed: ${err.message} Finish it on the student page.`;
      }
      setOpen(false);
      setForm(EMPTY);
      await load();
      setNotice(message);
      if (followUpError) setError(followUpError);
    } catch (err) {
      setError(err.message);
    }
  }

  async function deactivate(id) {
    if (!window.confirm("Deactivate this student? Past attendance stays. RFID scans will not match until the student is active again.")) return;
    try {
      await api(`/api/v1/students/${id}/deactivate`, { method: "POST" });
      setNotice("Student deactivated.");
      await load();
    } catch (err) {
      setError(err.message);
    }
  }

  async function remove(student) {
    if (!window.confirm(`Delete ${student.first_name} ${student.last_name}? This permanently removes the student and their card, enrollment, face template, and attendance.`)) return;
    try {
      await api(`/api/v1/students/${student.id}`, { method: "DELETE" });
      setNotice("Student deleted.");
      await load();
    } catch (err) {
      setError(err.message);
    }
  }

  const programChoices = programs.filter((item) => !form.department_id || String(item.department_id) === String(form.department_id));

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold">Students</h1>
          <p className="text-sm text-slate-500">Search by name, student number, department, or program.</p>
        </div>
        {admin && <Button onClick={() => setOpen(true)}>Add student</Button>}
      </div>
      <Banner kind="success">{notice}</Banner>
      <Banner>{error}</Banner>
      <form
        className="flex gap-2"
        onSubmit={(event) => {
          event.preventDefault();
          load(query, 1);
        }}
      >
        <TextInput placeholder="Search" value={query} onChange={(event) => setQuery(event.target.value)} />
        <Button type="submit" tone="quiet">Search</Button>
      </form>
      {rows === null && !error && <p className="text-sm text-slate-500">Loading students…</p>}
      {rows && rows.items.length === 0 && <Empty>No students match this view.</Empty>}
      {rows && rows.items.length > 0 && (
        <div className="overflow-x-auto rounded-2xl border border-[#e6dfd2] bg-white">
          <table className="min-w-full text-sm">
            <thead className="bg-slate-50 text-left text-slate-500">
              <tr>
                <th className="px-3 py-2">Number</th>
                <th className="px-3 py-2">Name</th>
                <th className="px-3 py-2">Department</th>
                <th className="px-3 py-2">Program</th>
                <th className="px-3 py-2">Status</th>
                <th className="px-3 py-2" />
              </tr>
            </thead>
            <tbody>
              {rows.items.map((student) => (
                <tr key={student.id} className="border-t border-slate-100">
                  <td className="px-3 py-2" dir="ltr">{student.student_number}</td>
                  <td className="px-3 py-2" dir="ltr">
                    <span className="flex items-center gap-2"><Avatar showPhoto={false} name={`${student.first_name} ${student.last_name}`} size={28} /><Link className="text-teal-800" href={`/students/${student.id}`}>{student.first_name} {student.last_name}</Link></span>
                  </td>
                  <td className="px-3 py-2" dir="ltr">{student.department_name || student.class_name || "—"}</td>
                  <td className="px-3 py-2" dir="ltr">{student.program_name || "—"}</td>
                  <td className="px-3 py-2">{student.is_active ? "Active" : "Inactive"}</td>
                  <td className="px-3 py-2 text-right space-x-3">
                    {admin && <Link className="text-teal-800" href={`/students/${student.id}`}>Edit</Link>}
                    {admin && student.is_active && (
                      <button type="button" className="text-slate-600" onClick={() => deactivate(student.id)}>Deactivate</button>
                    )}
                    {admin && (
                      <button type="button" className="text-rose-700" onClick={() => remove(student)}>Delete</button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {rows && rows.pages > 1 && (
        <div className="flex items-center gap-3 text-sm text-slate-600" data-testid="student-pager">
          <Button tone="quiet" disabled={page <= 1} onClick={() => load(query, page - 1)}>Previous</Button>
          <span>Page {rows.page} of {rows.pages} · {rows.total} students</span>
          <Button tone="quiet" disabled={page >= rows.pages} onClick={() => load(query, page + 1)}>Next</Button>
        </div>
      )}
      {open && (
        <Modal title="Add student" onClose={() => setOpen(false)}>
          <form className="space-y-3" onSubmit={create}>
            <Field label="Student number"><TextInput value={form.student_number} onChange={(event) => setForm({ ...form, student_number: event.target.value })} required /></Field>
            <Field label="First name"><TextInput value={form.first_name} onChange={(event) => setForm({ ...form, first_name: event.target.value })} required /></Field>
            <Field label="Last name"><TextInput value={form.last_name} onChange={(event) => setForm({ ...form, last_name: event.target.value })} required /></Field>
            <Field label="Department">
              <SelectInput
                value={form.department_id}
                onChange={(event) => setForm({ ...form, department_id: event.target.value, program_id: "" })}
                required
              >
                <option value="">{departments.length ? "Select a department" : "No departments yet"}</option>
                {departments.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
              </SelectInput>
            </Field>
            <Field label="Program">
              <SelectInput value={form.program_id} onChange={(event) => setForm({ ...form, program_id: event.target.value })}>
                <option value="">No program</option>
                {programChoices.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
              </SelectInput>
            </Field>
            <Field label="Email"><TextInput type="email" value={form.email} onChange={(event) => setForm({ ...form, email: event.target.value })} /></Field>
            <p className="pt-1 text-sm font-semibold text-slate-700">Optional: finish registration now</p>
            <Field label="RFID card UID"><TextInput value={form.card_uid} onChange={(event) => setForm({ ...form, card_uid: event.target.value })} placeholder="A3:B2-914C" /></Field>
            <Field label="Class">
              <SelectInput value={form.school_class_id} onChange={(event) => setForm({ ...form, school_class_id: event.target.value })}>
                <option value="">No class yet</option>
                {classes.map((item) => <option key={item.id} value={item.id}>{item.code}{item.name ? ` · ${item.name}` : ""}</option>)}
              </SelectInput>
            </Field>
            <Field label="Course">
              <SelectInput value={form.course_id} onChange={(event) => setForm({ ...form, course_id: event.target.value })} disabled={!form.school_class_id}>
                <option value="">No course yet</option>
                {courses.map((item) => <option key={item.id} value={item.id}>{item.code} · {item.name}</option>)}
              </SelectInput>
            </Field>
            <p className="text-xs text-slate-500">Face enrollment is done on the student page after saving, because it needs consent. Department is the student&apos;s home unit.</p>
            <Button type="submit">Save</Button>
          </form>
        </Modal>
      )}
    </div>
  );
}
