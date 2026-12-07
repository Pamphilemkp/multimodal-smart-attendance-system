// One place for "put this student in a class and a course". The Students page (new student),
// the student's own page and the Academics page all call this, so the steps cannot drift apart.
export async function placeStudent(api, studentId, { classId, courseId, cardUid } = {}) {
  const done = [];
  if (classId) {
    const existing = await api(`/api/v1/student-class-assignments?student_id=${studentId}&school_class_id=${classId}&active_only=true`);
    if (!existing.length) {
      await api(`/api/v1/school-classes/${classId}/students`, { method: "POST", body: { student_id: studentId } });
      done.push("added to class");
    }
    if (courseId) {
      await api(`/api/v1/courses/${courseId}/enrollments`, { method: "POST", body: { student_id: studentId, school_class_id: Number(classId) } });
      done.push("enrolled in course");
    }
  }
  if (cardUid && String(cardUid).trim()) {
    await api("/api/v1/rfid-cards", { method: "POST", body: { student_id: studentId, card_uid: String(cardUid).trim(), replace: false } });
    done.push("card assigned");
  }
  return done;
}
