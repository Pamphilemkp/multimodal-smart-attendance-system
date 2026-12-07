"use client";

import { useEffect, useState } from "react";
import { useSession } from "./Session";
import { Banner, Button, Empty, Field, SelectInput, ShortCode, TextInput } from "./ui";
import { api } from "../lib/api";
import { codeNameLabel, formatShortCode } from "../lib/codes.mjs";
import { linkForm, recordForm, rowsForSelect, timetableForm } from "../lib/editForms.mjs";

const DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
const TABS = [
  ["faculties", "Faculties"],
  ["departments", "Departments"],
  ["programs", "Programs"],
  ["courses", "Courses"],
  ["classes", "Classes"],
  ["years", "Academic years"],
  ["semesters", "Semesters"],
  ["assignments", "Assignments"],
  ["timetable", "Timetable"],
];
const KINDS = [
  ["faculty", "Faculty"],
  ["school", "School"],
  ["institute", "Institute"],
  ["vocational_school", "Vocational school"],
];
const LEVELS = [
  ["", "Not set"],
  ["associate", "Associate"],
  ["undergraduate", "Undergraduate"],
  ["master", "Master's"],
  ["doctoral", "Doctoral"],
  ["certificate", "Certificate"],
];
const TERMS = [
  ["", "Not set"],
  ["fall", "Fall"],
  ["spring", "Spring"],
  ["summer", "Summer"],
];

function labelOf(options, value) {
  const found = options.find(([id]) => id === value);
  return found ? found[1] : value || "—";
}

function idOrNull(value) {
  if (value === "" || value == null) return null;
  return Number(value);
}

function personLabel(students, id) {
  const student = students.find((item) => item.id === id);
  return student ? `${student.student_number} · ${student.first_name} ${student.last_name}` : `#${id}`;
}

function teacherLabel(teachers, id) {
  const teacher = teachers.find((item) => item.id === id);
  return teacher ? teacher.full_name : `#${id}`;
}

function CrudCard({ title, hint, columns, rows, empty, fields, blank, path, noun, onChanged, setError, setNotice }) {
  const [form, setForm] = useState(blank);
  const [editingId, setEditingId] = useState(null);

  function bodyFrom(source, id) {
    const body = {};
    fields.forEach((field) => {
      if (field.editOnly && !id) return;
      const raw = source[field.key];
      if (field.key === "is_active") {
        body.is_active = raw === "true" || raw === true;
        return;
      }
      if (field.numeric) {
        body[field.key] = idOrNull(raw);
        return;
      }
      if (field.optional && (raw === "" || raw == null)) {
        body[field.key] = null;
        return;
      }
      body[field.key] = raw;
    });
    return body;
  }

  async function submit(event) {
    event.preventDefault();
    setError("");
    try {
      await api(editingId ? `${path}/${editingId}` : path, {
        method: editingId ? "PATCH" : "POST",
        body: bodyFrom(form, editingId),
      });
      setNotice(editingId ? `${noun} updated.` : `${noun} created.`);
      setForm(blank);
      setEditingId(null);
      await onChanged();
    } catch (err) {
      setError(err.message);
    }
  }

  async function remove(row) {
    const label = row.name || (row.code ? formatShortCode(row.code) : noun);
    if (!window.confirm(`Delete ${noun.toLowerCase()} ${label}? This removes the record when nothing else uses it.`)) return;
    setError("");
    try {
      await api(`${path}/${row.id}`, { method: "DELETE" });
      setNotice(`${noun} deleted.`);
      if (editingId === row.id) {
        setEditingId(null);
        setForm(blank);
      }
      await onChanged();
    } catch (err) {
      setError(err.message);
    }
  }

  async function deactivate(row) {
    const label = row.name || (row.code ? formatShortCode(row.code) : noun);
    if (!window.confirm(`Deactivate ${noun.toLowerCase()} ${label}? The record stays, and past attendance stays.`)) return;
    setError("");
    try {
      await api(`${path}/${row.id}/deactivate`, { method: "POST" });
      setNotice(`${noun} deactivated.`);
      if (editingId === row.id) {
        setEditingId(null);
        setForm(blank);
      }
      await onChanged();
    } catch (err) {
      setError(err.message);
    }
  }

  function begin(row) {
    setForm(recordForm(blank, row, fields));
    setEditingId(row.id);
  }

  const visible = fields.filter((field) => !field.editOnly || editingId);

  return (
    <section className="space-y-3">
      <form onSubmit={submit} className="grid gap-3 rounded-2xl border border-[#e6dfd2] bg-white p-4 md:grid-cols-3">
        <div className="md:col-span-3">
          <h2 className="font-semibold">{editingId ? `Edit ${title.toLowerCase()}` : title}</h2>
          {hint ? <p className="mt-1 text-xs text-slate-500">{hint}</p> : null}
        </div>
        {visible.map((field) => {
          const options = field.optionsFor ? field.optionsFor(form) : field.options;
          const optionList = options || [];
          const currentValue = form[field.key] ?? "";
          const hasCurrent = currentValue === "" || optionList.some(([value]) => String(value) === String(currentValue));
          return (
            <div key={field.key} className={field.wide ? "md:col-span-3" : undefined}>
              <Field label={field.label} hint={field.hint}>
                {field.type === "select" ? (
                  <SelectInput value={currentValue} onChange={(event) => setForm({ ...form, [field.key]: event.target.value })} required={field.required}>
                    {!field.required && <option value="">Select</option>}
                    {field.required && <option value="">Select</option>}
                    {!hasCurrent ? <option value={currentValue}>{currentValue}</option> : null}
                    {optionList.map(([value, label]) => (
                      <option key={`${field.key}-${value}`} value={value}>{label}</option>
                    ))}
                  </SelectInput>
                ) : (
                  <TextInput
                    dir="ltr"
                    type={field.type || "text"}
                    value={form[field.key] ?? ""}
                    onChange={(event) => setForm({ ...form, [field.key]: event.target.value })}
                    required={field.required}
                    placeholder={field.placeholder}
                  />
                )}
              </Field>
            </div>
          );
        })}
        <div className="flex items-end gap-2">
          <Button type="submit">{editingId ? "Save changes" : `Add ${noun.toLowerCase()}`}</Button>
          {editingId ? (
            <Button type="button" tone="quiet" onClick={() => { setEditingId(null); setForm(blank); }}>Cancel</Button>
          ) : null}
        </div>
      </form>
      {rows.length === 0 ? <Empty>{empty}</Empty> : (
        <div className="overflow-x-auto rounded-2xl border border-[#e6dfd2] bg-white">
          <table className="min-w-full text-sm">
            <thead className="bg-slate-50 text-left text-slate-500">
              <tr>
                {columns.map((column) => <th key={column.header} className="px-3 py-2">{column.header}</th>)}
                <th className="px-3 py-2" />
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.id} className="border-t border-slate-100">
                  {columns.map((column) => <td key={column.header} className="px-3 py-2" dir="ltr">{column.render(row)}</td>)}
                  <td className="px-3 py-2 text-right whitespace-nowrap">
                    <button type="button" className="text-teal-800" onClick={() => begin(row)}>Edit</button>
                    {row.is_active ? <button type="button" className="ml-3 text-slate-600" onClick={() => deactivate(row)}>Deactivate</button> : null}
                    <button type="button" className="ml-3 text-rose-700" onClick={() => remove(row)}>Delete</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

function optionRows(rows, label, selected) {
  return rows
    .filter((item) => item.is_active !== false || String(item.id) === String(selected))
    .map((item) => [String(item.id), label(item)]);
}

function subjectLabel(item) {
  if (!item) return "";
  return item.code ? codeNameLabel(item.code, item.name) : item.name;
}

function classLabel(item) {
  if (!item) return "";
  return item.name ? codeNameLabel(item.code, item.name) : formatShortCode(item.code);
}

export function AcademicDesk() {
  const user = useSession();
  const admin = user.role === "administrator";
  const [tab, setTab] = useState("faculties");
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(true);

  function requestRecords() {
    return Promise.all([
      api("/api/v1/academic-units"),
      api("/api/v1/departments"),
      api("/api/v1/programs"),
      api("/api/v1/academic-years"),
      api("/api/v1/semesters"),
      api("/api/v1/school-classes?page_size=200"),
      api("/api/v1/courses?page_size=200"),
      api("/api/v1/students?page_size=200"),
      api("/api/v1/users?page_size=200"),
      api("/api/v1/devices?page_size=100"),
      api("/api/v1/timetable?active_only=false"),
      api("/api/v1/student-class-assignments?active_only=false"),
      api("/api/v1/enrollments?active_only=false"),
      api("/api/v1/teacher-class-assignments"),
      api("/api/v1/teacher-course-assignments"),
    ]).then(([
      units, departments, programs, years, semesters, classPage, coursePage, studentPage, userPage, devicePage,
      slots, members, enrolled, teacherClasses, teacherCourses,
    ]) => ({
      units,
      departments,
      programs,
      years,
      semesters,
      classes: classPage.items,
      courses: coursePage.items,
      students: studentPage.items,
      staff: userPage.items,
      teachers: userPage.items.filter((item) => item.is_active),
      devices: devicePage.items,
      timetable: slots,
      memberships: members,
      enrollments: enrolled,
      teacherClasses,
      teacherCourses,
    }));
  }

  function reload() {
    return requestRecords().then((payload) => {
      setData(payload);
      setLoading(false);
      return payload;
    });
  }

  useEffect(() => {
    if (!admin) return undefined;
    let cancelled = false;
    requestRecords()
      .then((payload) => {
        if (!cancelled) setData(payload);
      })
      .catch((err) => {
        if (!cancelled) setError(err.message);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [admin]);

  if (!admin) {
    return (
      <div className="space-y-2">
        <h1 className="text-2xl font-semibold">Academics</h1>
        <Banner kind="info">Only an administrator can change faculties, departments, programs, courses, classes, enrollments, and the timetable.</Banner>
      </div>
    );
  }

  const shared = {
    setError,
    setNotice,
    onChanged: () => reload().catch((err) => setError(err.message)),
  };

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-semibold">Academics</h1>
        <p className="mt-1 max-w-3xl text-sm text-slate-500">
          Faculty or school, then department, program, course, and class. A class is the teaching group, such as cu111 or st202.
          Type the room name on the class. The room is only the place where that class meets.
          This desk is not an official Cyprus International University system.
        </p>
      </div>
      <div className="flex flex-wrap gap-2">
        {TABS.map(([id, label]) => (
          <button
            key={id}
            type="button"
            onClick={() => setTab(id)}
            className={`rounded-lg px-3 py-1.5 text-sm ${tab === id ? "bg-teal-800 text-white" : "bg-white text-slate-700 ring-1 ring-slate-300"}`}
          >
            {label}
          </button>
        ))}
      </div>
      <Banner kind="success">{notice}</Banner>
      <Banner>{error}</Banner>
      {loading && <p className="text-sm text-slate-500">Loading academic records…</p>}
      {!loading && !data && <Empty>Academic records could not be loaded.</Empty>}
      {data && tab === "faculties" && (
        <CrudCard
          {...shared}
          title="Faculty or school"
          noun="Faculty or school"
          path="/api/v1/academic-units"
          hint="The public name is enough, for example Faculty of Engineering or School of Applied Sciences. A short code is optional and is not an official CIU code."
          empty="No faculties or schools yet."
          rows={data.units}
          blank={{ name: "", code: "", unit_kind: "faculty", is_active: "true" }}
          fields={[
            { key: "name", label: "Name", required: true },
            { key: "code", label: "Code", optional: true },
            { key: "unit_kind", label: "Kind", type: "select", required: true, options: KINDS },
            { key: "is_active", label: "Status", type: "select", editOnly: true, options: [["true", "Active"], ["false", "Inactive"]] },
          ]}
          columns={[
            { header: "Name", render: (row) => row.name },
            { header: "Code", render: (row) => (row.code ? <ShortCode value={row.code} /> : "—") },
            { header: "Kind", render: (row) => labelOf(KINDS, row.unit_kind) },
            { header: "Status", render: (row) => (row.is_active ? "Active" : "Inactive") },
          ]}
        />
      )}
      {data && tab === "departments" && (
        <CrudCard
          {...shared}
          title="Department"
          noun="Department"
          path="/api/v1/departments"
          hint="Name is required, for example Computer Engineering. A short code is optional. Leave it blank unless you use one internally."
          empty="No departments yet. Add a faculty or school first."
          rows={data.departments}
          blank={{ name: "", code: "", academic_unit_id: "", is_active: "true" }}
          fields={[
            { key: "name", label: "Name", required: true },
            { key: "code", label: "Code", optional: true },
            {
              key: "academic_unit_id",
              label: "Faculty / School",
              type: "select",
              required: true,
              numeric: true,
              optionsFor: (form) => optionRows(data.units, (item) => subjectLabel(item), form.academic_unit_id),
            },
            { key: "is_active", label: "Status", type: "select", editOnly: true, options: [["true", "Active"], ["false", "Inactive"]] },
          ]}
          columns={[
            { header: "Name", render: (row) => row.name },
            { header: "Code", render: (row) => (row.code ? <ShortCode value={row.code} /> : "—") },
            { header: "Faculty / School", render: (row) => data.units.find((item) => item.id === row.academic_unit_id)?.name || "—" },
            { header: "Status", render: (row) => (row.is_active ? "Active" : "Inactive") },
          ]}
        />
      )}
      {data && tab === "programs" && (
        <CrudCard
          {...shared}
          title="Program"
          noun="Program"
          path="/api/v1/programs"
          hint="A program needs a name and a level: associate, undergraduate, master's, or doctoral. It does not have a separate code."
          empty="No programs yet. Add a department first."
          rows={data.programs}
          blank={{ name: "", department_id: "", degree_level: "undergraduate", is_active: "true" }}
          fields={[
            { key: "name", label: "Name", required: true },
            {
              key: "department_id",
              label: "Department",
              type: "select",
              required: true,
              numeric: true,
              optionsFor: (form) => optionRows(data.departments, (item) => subjectLabel(item), form.department_id),
            },
            { key: "degree_level", label: "Level", type: "select", required: true, options: LEVELS.filter(([value]) => value) },
            { key: "is_active", label: "Status", type: "select", editOnly: true, options: [["true", "Active"], ["false", "Inactive"]] },
          ]}
          columns={[
            { header: "Name", render: (row) => row.name },
            { header: "Department", render: (row) => data.departments.find((item) => item.id === row.department_id)?.name || "—" },
            { header: "Level", render: (row) => labelOf(LEVELS, row.degree_level || "") },
            { header: "Status", render: (row) => (row.is_active ? "Active" : "Inactive") },
          ]}
        />
      )}
      {data && tab === "courses" && (
        <CrudCard
          {...shared}
          title="Course"
          noun="Course"
          path="/api/v1/courses"
          hint="A course is a subject taught in a semester. The name is required. A course code, such as CMPE111 on CIU's Computer Engineering list, is optional."
          empty="No courses yet."
          rows={data.courses}
          blank={{ name: "", code: "", description: "", department_id: "", program_id: "", semester_id: "", is_active: "true" }}
          fields={[
            { key: "name", label: "Name", required: true },
            { key: "code", label: "Code", optional: true },
            { key: "description", label: "Description", optional: true },
            {
              key: "department_id",
              label: "Department",
              type: "select",
              numeric: true,
              optional: true,
              optionsFor: (form) => optionRows(data.departments, (item) => subjectLabel(item), form.department_id),
            },
            {
              key: "program_id",
              label: "Program",
              type: "select",
              numeric: true,
              optional: true,
              optionsFor: (form) => optionRows(
                data.programs.filter((item) =>
                  !form.department_id
                  || String(item.department_id) === String(form.department_id)
                  || String(item.id) === String(form.program_id)
                ),
                (item) => subjectLabel(item),
                form.program_id,
              ),
            },
            {
              key: "semester_id",
              label: "Semester",
              type: "select",
              numeric: true,
              optional: true,
              optionsFor: (form) => optionRows(data.semesters, (item) => subjectLabel(item), form.semester_id),
            },
            { key: "is_active", label: "Status", type: "select", editOnly: true, options: [["true", "Active"], ["false", "Inactive"]] },
          ]}
          columns={[
            { header: "Name", render: (row) => row.name },
            { header: "Code", render: (row) => (row.code ? <ShortCode value={row.code} /> : "—") },
            { header: "Department", render: (row) => data.departments.find((item) => item.id === row.department_id)?.name || "—" },
            { header: "Status", render: (row) => (row.is_active ? "Active" : "Inactive") },
          ]}
        />
      )}
      {data && tab === "classes" && (
        <CrudCard
          {...shared}
          title="Class"
          noun="Class"
          path="/api/v1/school-classes"
          hint="Class means the teaching group. The class code, such as cu111 or st202, is required. Spaces are removed and the typed case is kept, so st 101 is stored as st101. Room is the place name, such as Lab 2. Choosing a program and a device on this form saves both with the class. If the room name is empty, the class code is used so the device still stays with the class."
          empty="No classes yet."
          rows={data.classes}
          blank={{ name: "", code: "", program_id: "", room_name: "", device_id: "", is_active: "true" }}
          fields={[
            { key: "code", label: "Class code", required: true },
            { key: "name", label: "Name", required: true },
            {
              key: "room_name",
              label: "Room",
              optional: true,
              wide: true,
              placeholder: "Lab 2",
              hint: "Where this class meets, for example Lab 2",
            },
            {
              key: "program_id",
              label: "Program",
              type: "select",
              numeric: true,
              optional: true,
              optionsFor: (form) => optionRows(data.programs, (item) => subjectLabel(item), form.program_id),
            },
            {
              key: "device_id",
              label: "Device in this room",
              type: "select",
              numeric: true,
              optional: true,
              optionsFor: (form) => (data.devices || [])
                .filter((item) => item.is_active !== false || String(item.id) === String(form.device_id))
                .map((item) => [String(item.id), `${item.name} (${item.device_id})`]),
            },
            { key: "is_active", label: "Status", type: "select", editOnly: true, options: [["true", "Active"], ["false", "Inactive"]] },
          ]}
          columns={[
            { header: "Code", render: (row) => <ShortCode value={row.code} /> },
            { header: "Name", render: (row) => row.name },
            { header: "Room", render: (row) => row.room_name || "—" },
            { header: "Program", render: (row) => data.programs.find((item) => item.id === row.program_id)?.name || "—" },
            { header: "Device", render: (row) => (data.devices || []).find((item) => item.id === row.device_id)?.name || "—" },
            { header: "Status", render: (row) => (row.is_active ? "Active" : "Inactive") },
          ]}
        />
      )}
      {data && tab === "years" && (
        <CrudCard
          {...shared}
          title="Academic year"
          noun="Academic year"
          path="/api/v1/academic-years"
          hint="Use a label such as 2026-2027. There is no separate code."
          empty="No academic years yet."
          rows={data.years}
          blank={{ name: "", starts_on: "", ends_on: "", is_active: "true" }}
          fields={[
            { key: "name", label: "Name", required: true },
            { key: "starts_on", label: "Starts", type: "date", required: true },
            { key: "ends_on", label: "Ends", type: "date", required: true },
            { key: "is_active", label: "Status", type: "select", editOnly: true, options: [["true", "Active"], ["false", "Inactive"]] },
          ]}
          columns={[
            { header: "Name", render: (row) => row.name },
            { header: "Dates", render: (row) => `${row.starts_on} – ${row.ends_on}` },
            { header: "Status", render: (row) => (row.is_active ? "Active" : "Inactive") },
          ]}
        />
      )}
      {data && tab === "semesters" && (
        <CrudCard
          {...shared}
          title="Semester"
          noun="Semester"
          path="/api/v1/semesters"
          hint="Fall, Spring, or Summer, as on the CIU academic calendar. There is no separate code."
          empty="No semesters yet. Add an academic year first."
          rows={data.semesters}
          blank={{ name: "", academic_year_id: "", term: "fall", starts_on: "", ends_on: "", is_active: "true" }}
          fields={[
            { key: "name", label: "Name", required: true },
            {
              key: "academic_year_id",
              label: "Academic year",
              type: "select",
              required: true,
              numeric: true,
              optionsFor: (form) => optionRows(data.years, (item) => subjectLabel(item), form.academic_year_id),
            },
            { key: "term", label: "Term", type: "select", required: true, options: TERMS.filter(([value]) => value) },
            { key: "starts_on", label: "Starts", type: "date", required: true },
            { key: "ends_on", label: "Ends", type: "date", required: true },
            { key: "is_active", label: "Status", type: "select", editOnly: true, options: [["true", "Active"], ["false", "Inactive"]] },
          ]}
          columns={[
            { header: "Name", render: (row) => row.name },
            { header: "Term", render: (row) => labelOf(TERMS, row.term || "") },
            { header: "Dates", render: (row) => `${row.starts_on} – ${row.ends_on}` },
            { header: "Status", render: (row) => (row.is_active ? "Active" : "Inactive") },
          ]}
        />
      )}
      {data && tab === "assignments" && (
        <AssignmentDesk data={data} {...shared} />
      )}
      {data && tab === "timetable" && (
        <TimetableDesk data={data} {...shared} />
      )}
    </div>
  );
}

function LinkTable({ columns, rows, empty, onEdit, onRemove, noun }) {
  if (rows.length === 0) return <Empty>{empty}</Empty>;
  return (
    <div className="overflow-x-auto rounded-2xl border border-[#e6dfd2] bg-white">
      <table className="min-w-full text-sm">
        <thead className="bg-slate-50 text-left text-slate-500">
          <tr>
            {columns.map((column) => <th key={column.header} className="px-3 py-2">{column.header}</th>)}
            <th className="px-3 py-2" />
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.id} className="border-t border-slate-100">
              {columns.map((column) => <td key={column.header} className="px-3 py-2" dir="ltr">{column.render(row)}</td>)}
              <td className="px-3 py-2 text-right whitespace-nowrap">
                <button type="button" className="text-teal-800" onClick={() => onEdit(row)}>Edit</button>
                <button
                  type="button"
                  className="ml-3 text-rose-700"
                  onClick={() => {
                    if (!window.confirm(`Delete this ${noun}? Attendance history stays. If the delete is blocked, the message explains why.`)) return;
                    onRemove(row);
                  }}
                >
                  Delete
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function AssignmentDesk({ data, onChanged, setError, setNotice }) {
  const [member, setMember] = useState({ id: null, school_class_id: "", student_id: "", course_id: "" });
  const [enrollment, setEnrollment] = useState({ id: null, course_id: "", school_class_id: "", student_id: "" });
  const [teacher, setTeacher] = useState({ user_id: "", school_class_id: "", course_id: "" });
  const [classEdit, setClassEdit] = useState(null);
  const [courseEdit, setCourseEdit] = useState(null);

  async function save(path, method, body, message) {
    setError("");
    try {
      await api(path, { method, body });
      setNotice(message);
      await onChanged();
      return true;
    } catch (err) {
      setError(err.message);
      return false;
    }
  }

  return (
    <div className="space-y-4">
      <form
        className="grid gap-3 rounded-2xl border border-[#e6dfd2] bg-white p-4 md:grid-cols-4"
        onSubmit={async (event) => {
          event.preventDefault();
          const body = member.id
            ? { student_id: Number(member.student_id), school_class_id: Number(member.school_class_id) }
            : { student_id: Number(member.student_id) };
          const path = member.id
            ? `/api/v1/student-class-assignments/${member.id}`
            : `/api/v1/school-classes/${member.school_class_id}/students`;
          const added = await save(path, member.id ? "PATCH" : "POST", body, member.id ? "Class membership updated." : "Student added to the class.");
          if (!added) return;
          if (member.course_id) {
            const enrolled = await save(
              `/api/v1/courses/${member.course_id}/enrollments`,
              "POST",
              { student_id: Number(member.student_id), school_class_id: Number(member.school_class_id) },
              "Student added to the class and enrolled in the course.",
            );
            if (!enrolled) return;
          }
          setMember({ id: null, school_class_id: "", student_id: "", course_id: "" });
        }}
      >
        <div className="md:col-span-3">
          <h2 className="font-semibold">{member.id ? "Edit class membership" : "Class and course"}</h2>
          <p className="mt-1 text-xs text-slate-500">A scan only accepts a student who is in the open class and enrolled in that course for the same class. Choose the course here so both are saved together.</p>
        </div>
        <Field label="Class">
          <SelectInput value={member.school_class_id} onChange={(event) => setMember({ ...member, school_class_id: event.target.value })} required>
            <option value="">Select</option>
            {rowsForSelect(data.classes, member.school_class_id).map((item) => <option key={item.id} value={item.id}>{item._placeholder ? `Saved #${item.id}` : classLabel(item)}</option>)}
          </SelectInput>
        </Field>
        <Field label="Student">
          <SelectInput value={member.student_id} onChange={(event) => setMember({ ...member, student_id: event.target.value })} required>
            <option value="">Select</option>
            {rowsForSelect(data.students, member.student_id).map((item) => <option key={item.id} value={item.id}>{item._placeholder ? `Saved #${item.id}` : personLabel(data.students, item.id)}</option>)}
          </SelectInput>
        </Field>
        <Field label="Course">
          <SelectInput value={member.course_id} onChange={(event) => setMember({ ...member, course_id: event.target.value })} required={!member.id}>
            <option value="">{member.id ? "Leave unchanged" : "Select"}</option>
            {rowsForSelect(data.courses, member.course_id).map((item) => <option key={item.id} value={item.id}>{item._placeholder ? `Saved #${item.id}` : subjectLabel(item)}</option>)}
          </SelectInput>
        </Field>
        <div className="flex items-end gap-2">
          <Button type="submit">{member.id ? "Save changes" : "Add to class and course"}</Button>
          {member.id ? <Button type="button" tone="quiet" onClick={() => setMember({ id: null, school_class_id: "", student_id: "", course_id: "" })}>Cancel</Button> : null}
        </div>
      </form>
      <LinkTable
        rows={data.memberships}
        empty="No class memberships yet."
        onEdit={(row) => setMember(linkForm(row, ["school_class_id", "student_id"]))}
        noun="class membership"
        onRemove={(row) => save(`/api/v1/student-class-assignments/${row.id}`, "DELETE", undefined, "Class membership deleted.")}
        columns={[
          { header: "Student", render: (row) => personLabel(data.students, row.student_id) },
          { header: "Class", render: (row) => classLabel(data.classes.find((item) => item.id === row.school_class_id)) },
          { header: "Status", render: (row) => (row.is_active ? "Active" : "Ended") },
        ]}
      />

      {enrollment.id ? (
      <form
        className="grid gap-3 rounded-2xl border border-[#e6dfd2] bg-white p-4 md:grid-cols-4"
        onSubmit={async (event) => {
          event.preventDefault();
          const body = {
            student_id: Number(enrollment.student_id),
            school_class_id: Number(enrollment.school_class_id),
          };
          const original = enrollment.id ? data.enrollments.find((item) => item.id === enrollment.id) : null;
          const transfer = Boolean(
            original &&
              original.is_active &&
              original.student_id === body.student_id &&
              original.course_id === Number(enrollment.course_id) &&
              original.school_class_id !== body.school_class_id
          );
          const path = transfer
            ? `/api/v1/enrollments/${enrollment.id}/transfer`
            : enrollment.id
              ? `/api/v1/enrollments/${enrollment.id}`
              : `/api/v1/courses/${enrollment.course_id}/enrollments`;
          const payload = transfer ? { school_class_id: body.school_class_id } : enrollment.id ? { ...body, course_id: Number(enrollment.course_id) } : body;
          const ok = await save(
            path,
            enrollment.id && !transfer ? "PATCH" : "POST",
            payload,
            transfer ? "Student transferred. The old enrollment is kept as history." : enrollment.id ? "Enrollment updated." : "Student enrolled in the course."
          );
          if (ok) setEnrollment({ id: null, course_id: "", school_class_id: "", student_id: "" });
        }}
      >
        <div className="md:col-span-4">
          <h2 className="font-semibold">Edit enrollment</h2>
          <p className="mt-1 text-xs text-slate-500">The student must already belong to the class. A student has one active enrollment per course. To move a student to another class, edit the enrollment and choose the new class: it is saved as a transfer and the old enrollment stays as history.</p>
        </div>
        <Field label="Course">
          <SelectInput value={enrollment.course_id} onChange={(event) => setEnrollment({ ...enrollment, course_id: event.target.value })} required>
            <option value="">Select</option>
            {rowsForSelect(data.courses, enrollment.course_id).map((item) => <option key={item.id} value={item.id}>{item._placeholder ? `Saved #${item.id}` : subjectLabel(item)}</option>)}
          </SelectInput>
        </Field>
        <Field label="Class">
          <SelectInput value={enrollment.school_class_id} onChange={(event) => setEnrollment({ ...enrollment, school_class_id: event.target.value })} required>
            <option value="">Select</option>
            {rowsForSelect(data.classes, enrollment.school_class_id).map((item) => <option key={item.id} value={item.id}>{item._placeholder ? `Saved #${item.id}` : classLabel(item)}</option>)}
          </SelectInput>
        </Field>
        <Field label="Student">
          <SelectInput value={enrollment.student_id} onChange={(event) => setEnrollment({ ...enrollment, student_id: event.target.value })} required>
            <option value="">Select</option>
            {rowsForSelect(data.students, enrollment.student_id).map((item) => <option key={item.id} value={item.id}>{item._placeholder ? `Saved #${item.id}` : item.student_number}</option>)}
          </SelectInput>
        </Field>
        <div className="flex items-end gap-2">
          <Button type="submit">{enrollment.id ? "Save changes" : "Enroll"}</Button>
          {enrollment.id ? <Button type="button" tone="quiet" onClick={() => setEnrollment({ id: null, course_id: "", school_class_id: "", student_id: "" })}>Cancel</Button> : null}
        </div>
      </form>
      ) : (
        <p className="text-xs text-slate-500">New students are added to a class and a course in the form above. Use Edit on an enrollment below to correct it or to transfer the student to another class.</p>
      )}
      <LinkTable
        rows={data.enrollments}
        empty="No enrollments yet."
        onEdit={(row) => setEnrollment(linkForm(row, ["course_id", "school_class_id", "student_id"]))}
        noun="enrollment"
        onRemove={(row) => save(`/api/v1/enrollments/${row.id}`, "DELETE", undefined, "Enrollment deleted.")}
        columns={[
          { header: "Student", render: (row) => personLabel(data.students, row.student_id) },
          { header: "Course", render: (row) => subjectLabel(data.courses.find((item) => item.id === row.course_id)) },
          { header: "Class", render: (row) => classLabel(data.classes.find((item) => item.id === row.school_class_id)) },
          { header: "Status", render: (row) => (row.is_active ? "Active" : "Ended") },
        ]}
      />

      <form
        className="grid gap-3 rounded-2xl border border-[#e6dfd2] bg-white p-4 md:grid-cols-4"
        onSubmit={async (event) => {
          event.preventDefault();
          setError("");
          try {
            await Promise.all([
              api("/api/v1/teacher-class-assignments", {
                method: "POST",
                body: { user_id: Number(teacher.user_id), school_class_id: Number(teacher.school_class_id) },
              }),
              api("/api/v1/teacher-course-assignments", {
                method: "POST",
                body: {
                  user_id: Number(teacher.user_id),
                  course_id: Number(teacher.course_id),
                  school_class_id: Number(teacher.school_class_id),
                },
              }),
            ]);
            setNotice("Lecturer assigned to the class and course.");
            setTeacher({ user_id: "", school_class_id: "", course_id: "" });
            await onChanged();
          } catch (err) {
            setError(err.message);
          }
        }}
      >
        <div className="md:col-span-4">
          <h2 className="font-semibold">Lecturer assignment</h2>
          <p className="mt-1 text-xs text-slate-500">A lecturer can open attendance only for a class and course they are assigned to. Edit or remove each assignment below.</p>
        </div>
        <Field label="Lecturer">
          <SelectInput value={teacher.user_id} onChange={(event) => setTeacher({ ...teacher, user_id: event.target.value })} required>
            <option value="">Select</option>
            {rowsForSelect(data.staff, teacher.user_id).map((item) => <option key={item.id} value={item.id}>{item._placeholder ? `Saved #${item.id}` : `${item.full_name} · ${item.role === "teacher" ? "Lecturer" : "Administrator"}`}</option>)}
          </SelectInput>
        </Field>
        <Field label="Class">
          <SelectInput value={teacher.school_class_id} onChange={(event) => setTeacher({ ...teacher, school_class_id: event.target.value })} required>
            <option value="">Select</option>
            {rowsForSelect(data.classes, teacher.school_class_id).map((item) => <option key={item.id} value={item.id}>{item._placeholder ? `Saved #${item.id}` : classLabel(item)}</option>)}
          </SelectInput>
        </Field>
        <Field label="Course">
          <SelectInput value={teacher.course_id} onChange={(event) => setTeacher({ ...teacher, course_id: event.target.value })} required>
            <option value="">Select</option>
            {rowsForSelect(data.courses, teacher.course_id).map((item) => <option key={item.id} value={item.id}>{item._placeholder ? `Saved #${item.id}` : subjectLabel(item)}</option>)}
          </SelectInput>
        </Field>
        <div className="flex items-end"><Button type="submit">Assign lecturer</Button></div>
      </form>

      {classEdit && (
        <form
          className="grid gap-3 rounded-2xl border border-[#e6dfd2] bg-white p-4 md:grid-cols-3"
          onSubmit={async (event) => {
            event.preventDefault();
            const ok = await save(
              `/api/v1/teacher-class-assignments/${classEdit.id}`,
              "PATCH",
              { user_id: Number(classEdit.user_id), school_class_id: Number(classEdit.school_class_id) },
              "Class assignment updated.",
            );
            if (ok) setClassEdit(null);
          }}
        >
          <h2 className="md:col-span-3 font-semibold">Edit class assignment</h2>
          <Field label="Lecturer">
            <SelectInput value={classEdit.user_id} onChange={(event) => setClassEdit({ ...classEdit, user_id: event.target.value })} required>
              {rowsForSelect(data.staff, classEdit.user_id).map((item) => <option key={item.id} value={item.id}>{item._placeholder ? `Saved #${item.id}` : item.full_name}</option>)}
            </SelectInput>
          </Field>
          <Field label="Class">
            <SelectInput value={classEdit.school_class_id} onChange={(event) => setClassEdit({ ...classEdit, school_class_id: event.target.value })} required>
              {rowsForSelect(data.classes, classEdit.school_class_id).map((item) => <option key={item.id} value={item.id}>{item._placeholder ? `Saved #${item.id}` : classLabel(item)}</option>)}
            </SelectInput>
          </Field>
          <div className="flex items-end gap-2">
            <Button type="submit">Save changes</Button>
            <Button type="button" tone="quiet" onClick={() => setClassEdit(null)}>Cancel</Button>
          </div>
        </form>
      )}
      <LinkTable
        rows={data.teacherClasses}
        empty="No lecturer class assignments yet."
        onEdit={(row) => setClassEdit(linkForm(row, ["user_id", "school_class_id"]))}
        noun="lecturer class assignment"
        onRemove={(row) => save(`/api/v1/teacher-class-assignments/${row.id}`, "DELETE", undefined, "Class assignment deleted.")}
        columns={[
          { header: "Lecturer", render: (row) => teacherLabel(data.staff, row.user_id) },
          { header: "Class", render: (row) => classLabel(data.classes.find((item) => item.id === row.school_class_id)) },
        ]}
      />

      {courseEdit && (
        <form
          className="grid gap-3 rounded-2xl border border-[#e6dfd2] bg-white p-4 md:grid-cols-4"
          onSubmit={async (event) => {
            event.preventDefault();
            const ok = await save(
              `/api/v1/teacher-course-assignments/${courseEdit.id}`,
              "PATCH",
              {
                user_id: Number(courseEdit.user_id),
                course_id: Number(courseEdit.course_id),
                school_class_id: Number(courseEdit.school_class_id),
              },
              "Course assignment updated.",
            );
            if (ok) setCourseEdit(null);
          }}
        >
          <h2 className="md:col-span-4 font-semibold">Edit course assignment</h2>
          <Field label="Lecturer">
            <SelectInput value={courseEdit.user_id} onChange={(event) => setCourseEdit({ ...courseEdit, user_id: event.target.value })} required>
              {rowsForSelect(data.staff, courseEdit.user_id).map((item) => <option key={item.id} value={item.id}>{item._placeholder ? `Saved #${item.id}` : item.full_name}</option>)}
            </SelectInput>
          </Field>
          <Field label="Course">
            <SelectInput value={courseEdit.course_id} onChange={(event) => setCourseEdit({ ...courseEdit, course_id: event.target.value })} required>
              {rowsForSelect(data.courses, courseEdit.course_id).map((item) => <option key={item.id} value={item.id}>{item._placeholder ? `Saved #${item.id}` : subjectLabel(item)}</option>)}
            </SelectInput>
          </Field>
          <Field label="Class">
            <SelectInput value={courseEdit.school_class_id} onChange={(event) => setCourseEdit({ ...courseEdit, school_class_id: event.target.value })} required>
              {rowsForSelect(data.classes, courseEdit.school_class_id).map((item) => <option key={item.id} value={item.id}>{item._placeholder ? `Saved #${item.id}` : classLabel(item)}</option>)}
            </SelectInput>
          </Field>
          <div className="flex items-end gap-2">
            <Button type="submit">Save changes</Button>
            <Button type="button" tone="quiet" onClick={() => setCourseEdit(null)}>Cancel</Button>
          </div>
        </form>
      )}
      <LinkTable
        rows={data.teacherCourses}
        empty="No lecturer course assignments yet."
        onEdit={(row) => setCourseEdit(linkForm(row, ["user_id", "course_id", "school_class_id"]))}
        noun="lecturer course assignment"
        onRemove={(row) => save(`/api/v1/teacher-course-assignments/${row.id}`, "DELETE", undefined, "Course assignment deleted.")}
        columns={[
          { header: "Lecturer", render: (row) => teacherLabel(data.staff, row.user_id) },
          { header: "Course", render: (row) => subjectLabel(data.courses.find((item) => item.id === row.course_id)) },
          { header: "Class", render: (row) => classLabel(data.classes.find((item) => item.id === row.school_class_id)) },
        ]}
      />
    </div>
  );
}

function TimetableDesk({ data, onChanged, setError, setNotice }) {
  const blank = {
    id: null,
    course_id: "",
    school_class_id: "",
    teacher_user_id: "",
    day_of_week: "0",
    start_time: "08:00",
    end_time: "08:45",
  };
  const [form, setForm] = useState(blank);
  const chosenClass = data.classes.find((item) => String(item.id) === String(form.school_class_id)) || null;

  function clock(value) {
    return value.length === 5 ? `${value}:00` : value;
  }

  return (
    <div className="space-y-3">
      <form
        className="grid gap-3 rounded-2xl border border-[#e6dfd2] bg-white p-4 md:grid-cols-3"
        onSubmit={async (event) => {
          event.preventDefault();
          setError("");
          const chosen = data.classes.find((item) => String(item.id) === String(form.school_class_id));
          if (!chosen?.room_name) {
            setError("Add a room name on this class before scheduling it.");
            return;
          }
          const body = {
            course_id: Number(form.course_id),
            school_class_id: Number(form.school_class_id),
            teacher_user_id: Number(form.teacher_user_id),
            day_of_week: Number(form.day_of_week),
            start_time: clock(form.start_time),
            end_time: clock(form.end_time),
          };
          try {
            await api(form.id ? `/api/v1/timetable/${form.id}` : "/api/v1/timetable", {
              method: form.id ? "PATCH" : "POST",
              body,
            });
            setNotice(form.id ? "Timetable entry updated." : "Timetable entry saved.");
            setForm(blank);
            await onChanged();
          } catch (err) {
            setError(err.message);
          }
        }}
      >
        <div className="md:col-span-3">
          <h2 className="font-semibold">{form.id ? "Edit timetable entry" : "Weekly timetable"}</h2>
          <p className="mt-1 text-xs text-slate-500">A class or lecturer cannot be booked twice at the same time. The room is the place name already stored on the class.</p>
        </div>
        <Field label="Course">
          <SelectInput value={form.course_id} onChange={(event) => setForm({ ...form, course_id: event.target.value })} required>
            <option value="">Select</option>
            {rowsForSelect(data.courses, form.course_id).map((item) => <option key={item.id} value={item.id}>{item._placeholder ? `Saved #${item.id}` : subjectLabel(item)}</option>)}
          </SelectInput>
        </Field>
        <Field label="Class">
          <SelectInput value={form.school_class_id} onChange={(event) => setForm({ ...form, school_class_id: event.target.value })} required>
            <option value="">Select</option>
            {rowsForSelect(data.classes, form.school_class_id).map((item) => <option key={item.id} value={item.id}>{item._placeholder ? `Saved #${item.id}` : `${classLabel(item)}${item.room_name ? ` · Room ${item.room_name}` : ""}`}</option>)}
          </SelectInput>
        </Field>
        <Field label="Lecturer">
          <SelectInput value={form.teacher_user_id} onChange={(event) => setForm({ ...form, teacher_user_id: event.target.value })} required>
            <option value="">Select</option>
            {rowsForSelect(data.staff, form.teacher_user_id).map((item) => <option key={item.id} value={item.id}>{item._placeholder ? `Saved #${item.id}` : item.full_name}</option>)}
          </SelectInput>
        </Field>
        <p className="md:col-span-3 text-sm text-slate-600">
          {chosenClass
            ? (chosenClass.room_name ? `Room ${chosenClass.room_name}` : "This class has no room yet. Type a room name on the class.")
            : "Choose a class. The room follows from that class."}
        </p>
        <Field label="Day">
          <SelectInput value={form.day_of_week} onChange={(event) => setForm({ ...form, day_of_week: event.target.value })}>
            {DAYS.map((name, index) => <option key={name} value={index}>{name}</option>)}
          </SelectInput>
        </Field>
        <div className="grid grid-cols-2 gap-2">
          <Field label="Start"><TextInput type="time" value={form.start_time} onChange={(event) => setForm({ ...form, start_time: event.target.value })} required /></Field>
          <Field label="End"><TextInput type="time" value={form.end_time} onChange={(event) => setForm({ ...form, end_time: event.target.value })} required /></Field>
        </div>
        <div className="md:col-span-3 flex gap-2">
          <Button type="submit">{form.id ? "Save changes" : "Add timetable entry"}</Button>
          {form.id ? <Button type="button" tone="quiet" onClick={() => setForm(blank)}>Cancel</Button> : null}
        </div>
      </form>
      {data.timetable.length === 0 ? <Empty>No weekly entries yet.</Empty> : (
        <div className="overflow-x-auto rounded-2xl border border-[#e6dfd2] bg-white">
          <table className="min-w-full text-sm">
            <thead className="bg-slate-50 text-left text-slate-500">
              <tr>
                <th className="px-3 py-2">When</th>
                <th className="px-3 py-2">Course</th>
                <th className="px-3 py-2">Class</th>
                <th className="px-3 py-2">Room</th>
                <th className="px-3 py-2">Lecturer</th>
                <th className="px-3 py-2">Status</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {data.timetable.map((item) => (
                <tr key={item.id} className="border-t border-slate-100">
                  <td className="px-3 py-2">{DAYS[item.day_of_week]} {String(item.start_time).slice(0, 5)}–{String(item.end_time).slice(0, 5)}</td>
                  <td className="px-3 py-2">{subjectLabel(data.courses.find((row) => row.id === item.course_id))}</td>
                  <td className="px-3 py-2">{classLabel(data.classes.find((row) => row.id === item.school_class_id))}</td>
                  <td className="px-3 py-2">{data.classes.find((row) => row.id === item.school_class_id)?.room_name || "—"}</td>
                  <td className="px-3 py-2">{teacherLabel(data.staff, item.teacher_user_id)}</td>
                  <td className="px-3 py-2">{item.is_active ? "Active" : "Inactive"}</td>
                  <td className="px-3 py-2 text-right whitespace-nowrap">
                    <button
                      type="button"
                      className="text-teal-800"
                      onClick={() => setForm(timetableForm(item))}
                    >
                      Edit
                    </button>
                    <button
                      type="button"
                      className="ml-3 text-rose-700"
                      onClick={async () => {
                        if (!window.confirm("Delete this timetable entry? Attendance history stays. If a session still uses it, the delete is refused.")) return;
                        setError("");
                        try {
                          await api(`/api/v1/timetable/${item.id}`, { method: "DELETE" });
                          setNotice("Timetable entry deleted.");
                          if (form.id === item.id) setForm(blank);
                          await onChanged();
                        } catch (err) {
                          setError(err.message);
                        }
                      }}
                    >
                      Delete
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
