import assert from "node:assert/strict";
import test from "node:test";
import {
  cardForm,
  deviceForm,
  linkForm,
  mergeLoadedSelects,
  programsForStudent,
  recordForm,
  studentFormFromRecord,
  timetableForm,
} from "./editForms.mjs";

const student = {
  student_number: "S410",
  first_name: "Grace",
  last_name: "Hopper",
  email: "grace@example.com",
  class_name: "Old group",
  department_id: 2,
  program_id: 7,
  is_active: true,
};

test("a loaded student program id is the select value", () => {
  const form = studentFormFromRecord(student);
  assert.equal(form.program_id, "7");
  assert.equal(form.department_id, "2");
  assert.equal(form.class_name, "Old group");
  assert.equal(form.email, "grace@example.com");
  assert.equal(form.is_active, true);
  const restored = mergeLoadedSelects({ ...form, program_id: "", department_id: "" }, student);
  assert.equal(restored.program_id, "7");
  assert.equal(restored.department_id, "2");
});

test("a student with no program opens with empty selects", () => {
  const form = studentFormFromRecord({
    ...student,
    department_id: null,
    program_id: null,
    email: null,
  });
  assert.equal(form.program_id, "");
  assert.equal(form.department_id, "");
  assert.equal(form.email, "");
  const restored = mergeLoadedSelects(form, { ...student, department_id: null, program_id: null });
  assert.equal(restored.program_id, "");
  assert.equal(restored.department_id, "");
});

test("the saved program stays in the list after the department options arrive", () => {
  const programs = [
    { id: 7, department_id: 2, name: "Computer Engineering" },
    { id: 8, department_id: 3, name: "Electrical Engineering" },
  ];
  const choices = programsForStudent(programs, "2", "7");
  assert.deepEqual(choices.map((item) => item.id), [7]);
  const late = programsForStudent([], "2", "7");
  assert.deepEqual(late, []);
  assert.equal(studentFormFromRecord(student).program_id, "7");
});

test("class, course, year, and semester edits keep stored ids", () => {
  const schoolClass = recordForm(
    { name: "", code: "", program_id: "", room_name: "", device_id: "", is_active: "true" },
    { name: "Studio", code: "st202", program_id: null, room_name: null, device_id: null, is_active: true },
  );
  assert.equal(schoolClass.program_id, "");
  assert.equal(schoolClass.room_name, "");
  assert.equal(schoolClass.code, "st202");
  const withRoom = recordForm(
    { name: "", code: "", program_id: "", room_name: "", device_id: "", is_active: "true" },
    { name: "Computing", code: "cu111", program_id: 4, room_name: "Lab 2", device_id: 8, is_active: false },
  );
  assert.equal(withRoom.program_id, "4");
  assert.equal(withRoom.room_name, "Lab 2");
  assert.equal(withRoom.device_id, "8");
  assert.equal(withRoom.is_active, "false");

  const course = recordForm(
    { name: "", code: "", description: "", department_id: "", program_id: "", semester_id: "", is_active: "true" },
    { name: "Networks", code: null, description: null, department_id: 2, program_id: 7, semester_id: null, is_active: true },
  );
  assert.equal(course.program_id, "7");
  assert.equal(course.department_id, "2");
  assert.equal(course.code, "");
  assert.equal(course.semester_id, "");

  const year = recordForm(
    { name: "", starts_on: "", ends_on: "", is_active: "true" },
    { name: "2026-2027", starts_on: "2026-09-07", ends_on: "2027-06-12", is_active: true },
  );
  assert.equal(year.starts_on, "2026-09-07");
  const semester = recordForm(
    { name: "", academic_year_id: "", term: "fall", starts_on: "", ends_on: "", is_active: "true" },
    { name: "Fall", academic_year_id: 3, term: "fall", starts_on: "2026-09-07", ends_on: "2027-01-15", is_active: true },
  );
  assert.equal(semester.academic_year_id, "3");
  assert.equal(semester.term, "fall");
});

test("device, card, assignment, and timetable edits select the saved foreign keys", () => {
  const device = deviceForm(
    {
      id: 9,
      device_id: "door-1",
      name: "Door",
      school_class_id: 4,
      device_mode: "simulation",
      camera_capture_url: null,
      classroom_id: 6,
      is_active: true,
    },
  );
  assert.equal(device.device_id, "door-1");
  assert.equal(device.school_class_id, "4");
  assert.equal(device.device_mode, "simulation");
  assert.equal(device.camera_capture_url, "");
  assert.equal(device.is_active, true);
  const unmatched = deviceForm(
    { id: 1, device_id: "node", name: "Node", school_class_id: null, device_mode: null, camera_capture_url: "http://10.0.0.8/capture", classroom_id: null, is_active: false },
    "12",
  );
  assert.equal(unmatched.school_class_id, "12");
  assert.equal(unmatched.device_mode, "physical");

  const card = cardForm({ id: 3, card_uid: "AA11BB", student_id: 5, is_active: true, student_number: "S410", student_name: "Grace Hopper" });
  assert.equal(card.card_uid, "AA11BB");
  assert.equal(card.student_id, "5");

  const membership = linkForm({ id: 1, school_class_id: 4, student_id: 5 }, ["school_class_id", "student_id"]);
  assert.equal(membership.school_class_id, "4");
  assert.equal(membership.student_id, "5");
  const enrollment = linkForm({ id: 2, course_id: 8, school_class_id: 4, student_id: 5 }, ["course_id", "school_class_id", "student_id"]);
  assert.equal(enrollment.course_id, "8");
  const courseAssignment = linkForm({ id: 6, user_id: 2, course_id: 8, school_class_id: 4 }, ["user_id", "course_id", "school_class_id"]);
  assert.equal(courseAssignment.user_id, "2");
  assert.equal(courseAssignment.school_class_id, "4");

  const slot = timetableForm({
    id: 11,
    course_id: 8,
    school_class_id: 4,
    teacher_user_id: 2,
    day_of_week: 1,
    start_time: "08:00:00",
    end_time: "08:45:00",
  });
  assert.equal(slot.course_id, "8");
  assert.equal(slot.school_class_id, "4");
  assert.equal(slot.teacher_user_id, "2");
  assert.equal(slot.start_time, "08:00");
  assert.equal(slot.end_time, "08:45");
});
