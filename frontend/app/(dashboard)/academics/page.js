"use client";

import { useEffect, useState } from "react";
import { useSession } from "../../../components/Session";
import { Banner, Button, CodeName, Empty, Field, TextInput } from "../../../components/ui";
import { api } from "../../../lib/api";
import { formatShortCode } from "../../../lib/codes.mjs";

const DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];

export default function AcademicsPage() {
  const user = useSession();
  const admin = user.role === "administrator";
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(true);
  const [classes, setClasses] = useState([]);
  const [courses, setCourses] = useState([]);
  const [students, setStudents] = useState([]);
  const [teachers, setTeachers] = useState([]);
  const [rooms, setRooms] = useState([]);
  const [timetable, setTimetable] = useState([]);
  const [memberships, setMemberships] = useState([]);
  const [enrollments, setEnrollments] = useState([]);
  const [classForm, setClassForm] = useState({ name: "", code: "" });
  const [courseForm, setCourseForm] = useState({ name: "", code: "" });
  const [memberForm, setMemberForm] = useState({ school_class_id: "", student_id: "" });
  const [enrollForm, setEnrollForm] = useState({ course_id: "", school_class_id: "", student_id: "" });
  const [teacherForm, setTeacherForm] = useState({ user_id: "", school_class_id: "", course_id: "" });
  const [slotForm, setSlotForm] = useState({
    course_id: "",
    school_class_id: "",
    teacher_user_id: "",
    classroom_id: "",
    day_of_week: "0",
    start_time: "08:00",
    end_time: "08:45",
  });

  async function load() {
    setLoading(true);
    setError("");
    try {
      const [classPage, coursePage, studentPage, userPage, roomPage, slots, members, enrolled] = await Promise.all([
        api("/api/v1/school-classes?page_size=100"),
        api("/api/v1/courses?page_size=100"),
        api("/api/v1/students?page_size=100&is_active=true"),
        api("/api/v1/users?page_size=100"),
        api("/api/v1/classrooms?page_size=100&is_active=true"),
        api("/api/v1/timetable?active_only=true"),
        api("/api/v1/student-class-assignments?active_only=true"),
        api("/api/v1/enrollments?active_only=true"),
      ]);
      setClasses(classPage.items);
      setCourses(coursePage.items);
      setStudents(studentPage.items);
      setTeachers(userPage.items.filter((item) => item.is_active));
      setRooms(roomPage.items);
      setTimetable(slots);
      setMemberships(members);
      setEnrollments(enrolled);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    if (!admin) return undefined;
    let cancelled = false;
    Promise.all([
      api("/api/v1/school-classes?page_size=100"),
      api("/api/v1/courses?page_size=100"),
      api("/api/v1/students?page_size=100&is_active=true"),
      api("/api/v1/users?page_size=100"),
      api("/api/v1/classrooms?page_size=100&is_active=true"),
      api("/api/v1/timetable?active_only=true"),
      api("/api/v1/student-class-assignments?active_only=true"),
      api("/api/v1/enrollments?active_only=true"),
    ])
      .then(([classPage, coursePage, studentPage, userPage, roomPage, slots, members, enrolled]) => {
        if (cancelled) return;
        setClasses(classPage.items);
        setCourses(coursePage.items);
        setStudents(studentPage.items);
        setTeachers(userPage.items.filter((item) => item.is_active));
        setRooms(roomPage.items);
        setTimetable(slots);
        setMemberships(members);
        setEnrollments(enrolled);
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

  async function submit(path, body, done) {
    setError("");
    try {
      await api(path, { method: "POST", body });
      setNotice(done);
      await load();
    } catch (err) {
      setError(err.message);
    }
  }

  if (!admin) {
    return (
      <div className="space-y-2">
        <h1 className="text-2xl font-semibold">Academics</h1>
        <Banner kind="info">Only an administrator can change classes, courses, enrollments, and the timetable.</Banner>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-semibold">Academics</h1>
        <p className="text-sm text-slate-500">Classes are teaching groups. Classrooms are rooms. A timetable conflict is rejected by the server.</p>
      </div>
      <Banner kind="success">{notice}</Banner>
      <Banner>{error}</Banner>
      {loading && <p className="text-sm text-slate-500">Loading academic records…</p>}
      {!loading && classes.length === 0 && courses.length === 0 && <Empty>No classes or courses yet.</Empty>}

      <form
        className="grid gap-3 rounded-2xl border border-[#e6dfd2] bg-white p-4 md:grid-cols-3"
        onSubmit={(event) => {
          event.preventDefault();
          submit("/api/v1/school-classes", classForm, "Class created.").then(() => setClassForm({ name: "", code: "" }));
        }}
      >
        <h2 className="md:col-span-3 font-semibold">Classes</h2>
        <Field label="Name"><TextInput value={classForm.name} onChange={(event) => setClassForm({ ...classForm, name: event.target.value })} required /></Field>
        <Field label="Code"><TextInput dir="ltr" value={classForm.code} onChange={(event) => setClassForm({ ...classForm, code: event.target.value })} required /></Field>
        <div className="flex items-end"><Button type="submit">Add class</Button></div>
        <ul className="md:col-span-3 text-sm text-slate-700">
          {classes.map((item) => (
            <li key={item.id} dir="ltr">
              <CodeName code={item.code} name={item.name} />
              {item.is_active ? "" : " · inactive"}
            </li>
          ))}
        </ul>
      </form>

      <form
        className="grid gap-3 rounded-2xl border border-[#e6dfd2] bg-white p-4 md:grid-cols-3"
        onSubmit={(event) => {
          event.preventDefault();
          submit("/api/v1/courses", courseForm, "Course created.").then(() => setCourseForm({ name: "", code: "" }));
        }}
      >
        <h2 className="md:col-span-3 font-semibold">Courses</h2>
        <Field label="Name"><TextInput value={courseForm.name} onChange={(event) => setCourseForm({ ...courseForm, name: event.target.value })} required /></Field>
        <Field label="Code"><TextInput dir="ltr" value={courseForm.code} onChange={(event) => setCourseForm({ ...courseForm, code: event.target.value })} required /></Field>
        <div className="flex items-end"><Button type="submit">Add course</Button></div>
        <ul className="md:col-span-3 text-sm text-slate-700">
          {courses.map((item) => (
            <li key={item.id} dir="ltr">
              <CodeName code={item.code} name={item.name} />
              {item.is_active ? "" : " · inactive"}
            </li>
          ))}
        </ul>
      </form>

      <form
        className="grid gap-3 rounded-2xl border border-[#e6dfd2] bg-white p-4 md:grid-cols-3"
        onSubmit={(event) => {
          event.preventDefault();
          submit(`/api/v1/school-classes/${memberForm.school_class_id}/students`, { student_id: Number(memberForm.student_id) }, "Student assigned to the class.");
        }}
      >
        <h2 className="md:col-span-3 font-semibold">Student class</h2>
        <Field label="Class">
          <select className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" value={memberForm.school_class_id} onChange={(event) => setMemberForm({ ...memberForm, school_class_id: event.target.value })} required>
            <option value="">Select</option>
            {classes.filter((item) => item.is_active).map((item) => <option key={item.id} dir="ltr" value={item.id}>{formatShortCode(item.code)}</option>)}
          </select>
        </Field>
        <Field label="Student">
          <select className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" value={memberForm.student_id} onChange={(event) => setMemberForm({ ...memberForm, student_id: event.target.value })} required>
            <option value="">Select</option>
            {students.map((item) => <option key={item.id} value={item.id}>{item.student_number} · {item.first_name} {item.last_name}</option>)}
          </select>
        </Field>
        <div className="flex items-end"><Button type="submit">Assign</Button></div>
        <p className="md:col-span-3 text-xs text-slate-500">{memberships.length} active class assignment{memberships.length === 1 ? "" : "s"}.</p>
      </form>

      <form
        className="grid gap-3 rounded-2xl border border-[#e6dfd2] bg-white p-4 md:grid-cols-4"
        onSubmit={(event) => {
          event.preventDefault();
          submit(
            `/api/v1/courses/${enrollForm.course_id}/enrollments`,
            { student_id: Number(enrollForm.student_id), school_class_id: Number(enrollForm.school_class_id) },
            "Student enrolled in the course.",
          );
        }}
      >
        <h2 className="md:col-span-4 font-semibold">Course enrollment</h2>
        <Field label="Course">
          <select className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" value={enrollForm.course_id} onChange={(event) => setEnrollForm({ ...enrollForm, course_id: event.target.value })} required>
            <option value="">Select</option>
            {courses.filter((item) => item.is_active).map((item) => <option key={item.id} dir="ltr" value={item.id}>{formatShortCode(item.code)}</option>)}
          </select>
        </Field>
        <Field label="Class">
          <select className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" value={enrollForm.school_class_id} onChange={(event) => setEnrollForm({ ...enrollForm, school_class_id: event.target.value })} required>
            <option value="">Select</option>
            {classes.filter((item) => item.is_active).map((item) => <option key={item.id} dir="ltr" value={item.id}>{formatShortCode(item.code)}</option>)}
          </select>
        </Field>
        <Field label="Student">
          <select className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" value={enrollForm.student_id} onChange={(event) => setEnrollForm({ ...enrollForm, student_id: event.target.value })} required>
            <option value="">Select</option>
            {students.map((item) => <option key={item.id} value={item.id}>{item.student_number}</option>)}
          </select>
        </Field>
        <div className="flex items-end"><Button type="submit">Enroll</Button></div>
        <p className="md:col-span-4 text-xs text-slate-500">{enrollments.length} active enrollment{enrollments.length === 1 ? "" : "s"}. The student must already belong to the class.</p>
      </form>

      <form
        className="grid gap-3 rounded-2xl border border-[#e6dfd2] bg-white p-4 md:grid-cols-4"
        onSubmit={(event) => {
          event.preventDefault();
          Promise.all([
            api("/api/v1/teacher-class-assignments", {
              method: "POST",
              body: { user_id: Number(teacherForm.user_id), school_class_id: Number(teacherForm.school_class_id) },
            }),
            api("/api/v1/teacher-course-assignments", {
              method: "POST",
              body: {
                user_id: Number(teacherForm.user_id),
                course_id: Number(teacherForm.course_id),
                school_class_id: Number(teacherForm.school_class_id),
              },
            }),
          ])
            .then(() => {
              setNotice("Teacher assigned to the class and course.");
              return load();
            })
            .catch((err) => setError(err.message));
        }}
      >
        <h2 className="md:col-span-4 font-semibold">Teacher assignment</h2>
        <Field label="Teacher">
          <select className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" value={teacherForm.user_id} onChange={(event) => setTeacherForm({ ...teacherForm, user_id: event.target.value })} required>
            <option value="">Select</option>
            {teachers.map((item) => <option key={item.id} value={item.id}>{item.full_name} · {item.role}</option>)}
          </select>
        </Field>
        <Field label="Class">
          <select className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" value={teacherForm.school_class_id} onChange={(event) => setTeacherForm({ ...teacherForm, school_class_id: event.target.value })} required>
            <option value="">Select</option>
            {classes.filter((item) => item.is_active).map((item) => <option key={item.id} dir="ltr" value={item.id}>{formatShortCode(item.code)}</option>)}
          </select>
        </Field>
        <Field label="Course">
          <select className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" value={teacherForm.course_id} onChange={(event) => setTeacherForm({ ...teacherForm, course_id: event.target.value })} required>
            <option value="">Select</option>
            {courses.filter((item) => item.is_active).map((item) => <option key={item.id} dir="ltr" value={item.id}>{formatShortCode(item.code)}</option>)}
          </select>
        </Field>
        <div className="flex items-end"><Button type="submit">Assign teacher</Button></div>
      </form>

      <form
        className="grid gap-3 rounded-2xl border border-[#e6dfd2] bg-white p-4 md:grid-cols-3"
        onSubmit={(event) => {
          event.preventDefault();
          submit("/api/v1/timetable", {
            course_id: Number(slotForm.course_id),
            school_class_id: Number(slotForm.school_class_id),
            teacher_user_id: Number(slotForm.teacher_user_id),
            classroom_id: Number(slotForm.classroom_id),
            day_of_week: Number(slotForm.day_of_week),
            start_time: slotForm.start_time.length === 5 ? `${slotForm.start_time}:00` : slotForm.start_time,
            end_time: slotForm.end_time.length === 5 ? `${slotForm.end_time}:00` : slotForm.end_time,
          }, "Timetable entry saved.");
        }}
      >
        <h2 className="md:col-span-3 font-semibold">Weekly timetable</h2>
        <Field label="Course">
          <select className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" value={slotForm.course_id} onChange={(event) => setSlotForm({ ...slotForm, course_id: event.target.value })} required>
            <option value="">Select</option>
            {courses.filter((item) => item.is_active).map((item) => <option key={item.id} dir="ltr" value={item.id}>{formatShortCode(item.code)}</option>)}
          </select>
        </Field>
        <Field label="Class">
          <select className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" value={slotForm.school_class_id} onChange={(event) => setSlotForm({ ...slotForm, school_class_id: event.target.value })} required>
            <option value="">Select</option>
            {classes.filter((item) => item.is_active).map((item) => <option key={item.id} dir="ltr" value={item.id}>{formatShortCode(item.code)}</option>)}
          </select>
        </Field>
        <Field label="Teacher">
          <select className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" value={slotForm.teacher_user_id} onChange={(event) => setSlotForm({ ...slotForm, teacher_user_id: event.target.value })} required>
            <option value="">Select</option>
            {teachers.map((item) => <option key={item.id} value={item.id}>{item.full_name}</option>)}
          </select>
        </Field>
        <Field label="Classroom">
          <select className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" value={slotForm.classroom_id} onChange={(event) => setSlotForm({ ...slotForm, classroom_id: event.target.value })} required>
            <option value="">Select</option>
            {rooms.map((item) => <option key={item.id} dir="ltr" value={item.id}>{formatShortCode(item.code)}</option>)}
          </select>
        </Field>
        <Field label="Day">
          <select className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" value={slotForm.day_of_week} onChange={(event) => setSlotForm({ ...slotForm, day_of_week: event.target.value })}>
            {DAYS.map((name, index) => <option key={name} value={index}>{name}</option>)}
          </select>
        </Field>
        <div className="grid grid-cols-2 gap-2">
          <Field label="Start"><TextInput type="time" value={slotForm.start_time} onChange={(event) => setSlotForm({ ...slotForm, start_time: event.target.value })} required /></Field>
          <Field label="End"><TextInput type="time" value={slotForm.end_time} onChange={(event) => setSlotForm({ ...slotForm, end_time: event.target.value })} required /></Field>
        </div>
        <div className="md:col-span-3"><Button type="submit">Add timetable entry</Button></div>
        {timetable.length === 0 && <p className="md:col-span-3 text-sm text-slate-500">No weekly entries yet.</p>}
        {timetable.length > 0 && (
          <ul className="md:col-span-3 space-y-1 text-sm">
            {timetable.map((item) => (
              <li key={item.id}>
                {DAYS[item.day_of_week]} {String(item.start_time).slice(0, 5)}–{String(item.end_time).slice(0, 5)} · course {item.course_id} · class {item.school_class_id} · room {item.classroom_id} · teacher {item.teacher_user_id}
              </li>
            ))}
          </ul>
        )}
      </form>
    </div>
  );
}
