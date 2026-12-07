"use client";

import { useEffect, useRef, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { api } from "../../../../lib/api";
import { placeStudent } from "../../../../lib/registration.mjs";
import {
  departmentsForStudent,
  mergeLoadedSelects,
  programsForStudent,
  studentFormFromRecord,
} from "../../../../lib/editForms.mjs";
import { useSession } from "../../../../components/Session";
import { Avatar, Banner, Button, Field, Panel, SelectInput, TextInput } from "../../../../components/ui";

export default function StudentDetailPage() {
  const params = useParams();
  const router = useRouter();
  const user = useSession();
  const admin = user.role === "administrator";
  const [student, setStudent] = useState(null);
  const [face, setFace] = useState(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [uid, setUid] = useState("");
  const [replace, setReplace] = useState(false);
  const [consent, setConsent] = useState(false);
  const [file, setFile] = useState(null);
  const [preview, setPreview] = useState("");
  const [photoVersion, setPhotoVersion] = useState(0);
  const [departments, setDepartments] = useState([]);
  const [programs, setPrograms] = useState([]);
  const [identity, setIdentity] = useState(null);
  const [classes, setClasses] = useState([]);
  const [courses, setCourses] = useState([]);
  const [placements, setPlacements] = useState([]);
  const [place, setPlace] = useState({ school_class_id: "", course_id: "" });
  const loadedStudent = useRef(null);

  async function load() {
    const [person, status] = await Promise.all([
      api(`/api/v1/students/${params.id}`),
      api(`/api/v1/students/${params.id}/face/status`),
    ]);
    loadedStudent.current = person;
    setStudent(person);
    setFace(status);
    setIdentity(studentFormFromRecord(person));
  }

  useEffect(() => {
    let cancelled = false;
    loadedStudent.current = null;
    Promise.all([
      api(`/api/v1/students/${params.id}`),
      api(`/api/v1/students/${params.id}/face/status`),
    ])
      .then(([person, status]) => {
        if (cancelled) return;
        loadedStudent.current = person;
        setStudent(person);
        setFace(status);
        setIdentity(studentFormFromRecord(person));
      })
      .catch((err) => {
        if (!cancelled) setError(err.message);
      });
    api(`/api/v1/enrollments?student_id=${params.id}&active_only=true`)
      .then((rows) => { if (!cancelled) setPlacements(rows); })
      .catch(() => {});
    if (admin) {
      Promise.all([api("/api/v1/school-classes?page_size=200"), api("/api/v1/courses?page_size=200")])
        .then(([classPage, coursePage]) => {
          if (cancelled) return;
          setClasses((classPage.items || []).filter((item) => item.is_active !== false));
          setCourses((coursePage.items || []).filter((item) => item.is_active !== false));
        })
        .catch(() => {});
      Promise.all([api("/api/v1/departments"), api("/api/v1/programs")])
        .then(([departmentRows, programRows]) => {
          if (cancelled) return;
          setDepartments(departmentRows);
          setPrograms(programRows);
          const person = loadedStudent.current;
          if (person) setIdentity((current) => mergeLoadedSelects(current, person));
        })
        .catch((err) => {
          if (!cancelled) setError(err.message);
        });
    }
    return () => {
      cancelled = true;
    };
  }, [params.id, admin]);

  async function assign(event) {
    event.preventDefault();
    setError("");
    try {
      await api("/api/v1/rfid-cards", { method: "POST", body: { student_id: Number(params.id), card_uid: uid, replace } });
      setNotice("RFID card assigned.");
      setUid("");
      await load();
    } catch (err) {
      setError(err.message);
    }
  }

  async function addPlacement(event) {
    event.preventDefault();
    setError("");
    try {
      await placeStudent(api, Number(params.id), { classId: place.school_class_id, courseId: place.course_id });
      setNotice("Student added to the class and enrolled in the course.");
      setPlace({ school_class_id: "", course_id: "" });
      setPlacements(await api(`/api/v1/enrollments?student_id=${params.id}&active_only=true`));
    } catch (err) {
      setError(err.message);
    }
  }

  async function enroll(event) {
    event.preventDefault();
    setError("");
    if (!file) {
      setError("Choose an image first.");
      return;
    }
    const body = new FormData();
    body.append("image", file);
    body.append("consent_acknowledged", consent ? "true" : "false");
    try {
      await api(`/api/v1/students/${params.id}/face/enroll`, { method: "POST", body });
      setNotice("Face enrolled. A small encrypted preview of the photo is kept for this page; it is never used for matching.");
      setConsent(false);
      chooseFile(null);
      setPhotoVersion((value) => value + 1);
      await load();
    } catch (err) {
      setError(err.message);
    }
  }

  function chooseFile(next) {
    setFile(next);
    setPreview((current) => {
      if (current) URL.revokeObjectURL(current);
      return next ? URL.createObjectURL(next) : "";
    });
  }

  async function removeFace() {
    if (!window.confirm("Delete enrolled templates and revoke attendance-verification consent?")) return;
    try {
      await api(`/api/v1/students/${params.id}/face`, { method: "DELETE" });
      setNotice("Enrollment and photo preview deleted.");
      setPhotoVersion((value) => value + 1);
      await load();
    } catch (err) {
      setError(err.message);
    }
  }

  if (!student) return <p className="text-sm text-slate-500">Loading student…</p>;

  return (
    <div className="space-y-4">
      <header className="flex flex-wrap items-center gap-5 rounded-3xl bg-gradient-to-br from-teal-900 via-teal-800 to-emerald-700 p-6 text-white shadow-lg">
        <Avatar studentId={Number(params.id)} name={`${student.first_name} ${student.last_name}`} size={96} version={photoVersion} />
        <div className="min-w-0">
          <h1 className="truncate text-3xl font-semibold tracking-tight" dir="ltr">{student.first_name} {student.last_name}</h1>
          <p className="mt-1 text-sm text-teal-50/90" dir="ltr">
            {student.student_number} · {student.department_name || student.class_name || "No department"}
            {student.program_name ? ` · ${student.program_name}` : ""}
          </p>
          <div className="mt-3 flex flex-wrap gap-2 text-xs font-medium">
            <span className="rounded-full bg-white/20 px-2.5 py-1">{student.is_active ? "Active" : "Inactive"}</span>
            <span className="rounded-full bg-white/20 px-2.5 py-1">{face?.enrolled ? "Face enrolled" : "No enrolled face"}</span>
            <span className="rounded-full bg-white/20 px-2.5 py-1">{student.active_card_uid ? `Card ${student.active_card_uid}` : "No card"}</span>
          </div>
        </div>
      </header>
      {admin && identity && (
        <Panel title="Department and program">
          <form
            className="grid gap-3 md:grid-cols-2"
            onSubmit={async (event) => {
              event.preventDefault();
              setError("");
              try {
                await api(`/api/v1/students/${params.id}`, {
                  method: "PATCH",
                  body: {
                    student_number: identity.student_number,
                    first_name: identity.first_name,
                    last_name: identity.last_name,
                    email: identity.email,
                    class_name: identity.class_name,
                    department_id: identity.department_id ? Number(identity.department_id) : null,
                    program_id: identity.program_id ? Number(identity.program_id) : null,
                  },
                });
                setNotice("Student record updated.");
                await load();
              } catch (err) {
                setError(err.message);
              }
            }}
          >
            <Field label="Student number"><TextInput value={identity.student_number} onChange={(event) => setIdentity({ ...identity, student_number: event.target.value })} required /></Field>
            <Field label="Email"><TextInput type="email" value={identity.email} onChange={(event) => setIdentity({ ...identity, email: event.target.value })} /></Field>
            <Field label="First name"><TextInput value={identity.first_name} onChange={(event) => setIdentity({ ...identity, first_name: event.target.value })} required /></Field>
            <Field label="Last name"><TextInput value={identity.last_name} onChange={(event) => setIdentity({ ...identity, last_name: event.target.value })} required /></Field>
            <Field label="Class group" hint="Older text still stored on this student. Teaching groups such as cu111 are assigned under Academics.">
              <TextInput value={identity.class_name} onChange={(event) => setIdentity({ ...identity, class_name: event.target.value })} />
            </Field>
            <Field label="Department">
              <SelectInput
                value={identity.department_id}
                onChange={(event) => {
                  const department_id = event.target.value;
                  setIdentity((current) => {
                    if (!current || department_id === current.department_id) return current;
                    const listed = departments.some((item) => String(item.id) === String(current.department_id));
                    if (department_id === "" && current.department_id && !listed && departments.length === 0) return current;
                    return { ...current, department_id, program_id: "" };
                  });
                }}
                required
              >
                <option value="">Select a department</option>
                {identity.department_id && !departments.some((item) => String(item.id) === String(identity.department_id)) ? (
                  <option value={identity.department_id}>{student.department_name || "Saved department"}</option>
                ) : null}
                {departmentsForStudent(departments, identity.department_id).map((item) => (
                  <option key={item.id} value={item.id}>{item.name}</option>
                ))}
              </SelectInput>
            </Field>
            <Field label="Program">
              <SelectInput value={identity.program_id} onChange={(event) => setIdentity({ ...identity, program_id: event.target.value })}>
                <option value="">No program</option>
                {identity.program_id && !programsForStudent(programs, identity.department_id, identity.program_id).some((item) => String(item.id) === String(identity.program_id)) ? (
                  <option value={identity.program_id}>{student.program_name || "Saved program"}</option>
                ) : null}
                {programsForStudent(programs, identity.department_id, identity.program_id).map((item) => (
                  <option key={item.id} value={item.id}>{item.name}</option>
                ))}
              </SelectInput>
            </Field>
            <div className="md:col-span-2 flex gap-2">
              <Button type="submit">Save record</Button>
              <Button
                type="button"
                tone={student.is_active ? "danger" : "quiet"}
                onClick={async () => {
                  setError("");
                  try {
                    if (student.is_active) {
                      if (!window.confirm("Deactivate this student? Past attendance stays.")) return;
                      await api(`/api/v1/students/${params.id}/deactivate`, { method: "POST" });
                      setNotice("Student deactivated. Past attendance stays.");
                    } else {
                      await api(`/api/v1/students/${params.id}`, { method: "PATCH", body: { is_active: true } });
                      setNotice("Student reactivated.");
                    }
                    await load();
                  } catch (err) {
                    setError(err.message);
                  }
                }}
              >
                {student.is_active ? "Deactivate" : "Reactivate"}
              </Button>
              <Button
                type="button"
                tone="danger"
                onClick={async () => {
                  if (!window.confirm("Delete this student? This permanently removes the student and their card, enrollment, face template, and attendance.")) return;
                  setError("");
                  try {
                    await api(`/api/v1/students/${params.id}`, { method: "DELETE" });
                    router.push("/students");
                  } catch (err) {
                    setError(err.message);
                  }
                }}
              >
                Delete
              </Button>
            </div>
          </form>
        </Panel>
      )}
      <Banner kind="success">{notice}</Banner>
      <Banner>{error}</Banner>
      <div className="grid gap-4 lg:grid-cols-2">
        <Panel title="RFID card">
          <p className="mb-3 text-sm text-slate-600">Active card: {student.active_card_uid || "None"}</p>
          {admin && (
            <form className="space-y-3" onSubmit={assign}>
              <Field label="Card UID">
                <TextInput value={uid} onChange={(event) => setUid(event.target.value)} placeholder="A3:B2-914C" required />
              </Field>
              <label className="flex items-center gap-2 text-sm">
                <input type="checkbox" checked={replace} onChange={(event) => setReplace(event.target.checked)} />
                Replace the current active card
              </label>
              <Button type="submit">Assign card</Button>
            </form>
          )}
        </Panel>
        <Panel title="Class and course">
          <p className="mb-3 text-sm text-slate-600">
            {placements.length
              ? `Enrolled in ${placements.map((row) => `${courses.find((c) => c.id === row.course_id)?.code || `course ${row.course_id}`} (${classes.find((c) => c.id === row.school_class_id)?.code || `class ${row.school_class_id}`})`).join(", ")}`
              : "Not enrolled in any course yet. A scan is rejected until the student is in a class and a course."}
          </p>
          {admin && (
            <form className="space-y-3" onSubmit={addPlacement}>
              <Field label="Class">
                <SelectInput value={place.school_class_id} onChange={(event) => setPlace({ ...place, school_class_id: event.target.value })} required>
                  <option value="">Select</option>
                  {classes.map((item) => <option key={item.id} value={item.id}>{item.code}{item.name ? ` · ${item.name}` : ""}</option>)}
                </SelectInput>
              </Field>
              <Field label="Course">
                <SelectInput value={place.course_id} onChange={(event) => setPlace({ ...place, course_id: event.target.value })} required>
                  <option value="">Select</option>
                  {courses.map((item) => <option key={item.id} value={item.id}>{item.code} · {item.name}</option>)}
                </SelectInput>
              </Field>
              <Button type="submit">Add to class and course</Button>
            </form>
          )}
        </Panel>
        <Panel title="Face enrollment">
          <p className="mb-2 text-sm text-slate-600">
            {face?.enrolled ? `${face.active_template_count} enrolled face template(s)` : "No enrolled face"}
            {face?.consent_active ? " · consent recorded" : " · no active consent"}
          </p>
          {face?.has_photo && (
            <div className="mb-3 flex items-center gap-3 rounded-xl bg-slate-50 p-3">
              <Avatar studentId={Number(params.id)} name={`${student.first_name} ${student.last_name}`} size={80} version={photoVersion} />
              <p className="text-xs text-slate-600">Saved preview. Only administrators and staff signed in here can see it. It is stored encrypted, is not used for matching, and is deleted with the enrollment.</p>
            </div>
          )}
          <p className="mb-3 text-sm text-slate-500">Purpose is fixed: attendance verification only. The face is turned into an encrypted template; a small encrypted preview is kept for this page.</p>
          {admin && (
            <form className="space-y-3" onSubmit={enroll}>
              <Field label="JPEG or PNG">
                <input type="file" accept="image/jpeg,image/png" onChange={(event) => chooseFile(event.target.files?.[0] || null)} />
              </Field>
              {preview && (
                // eslint-disable-next-line @next/next/no-img-element
                <img src={preview} alt="Selected photo preview" className="h-32 w-32 rounded-xl object-cover ring-1 ring-slate-200" />
              )}
              <label className="flex items-start gap-2 text-sm">
                <input type="checkbox" checked={consent} onChange={(event) => setConsent(event.target.checked)} />
                I confirm this enrollment is authorized for attendance verification, that a small preview of the photo may be kept on this student page, and that both can be revoked.
              </label>
              <div className="flex gap-2">
                <Button type="submit">Save face</Button>
                {face?.enrolled && <Button type="button" tone="danger" onClick={removeFace}>Delete enrollment</Button>}
              </div>
            </form>
          )}
        </Panel>
      </div>
    </div>
  );
}
