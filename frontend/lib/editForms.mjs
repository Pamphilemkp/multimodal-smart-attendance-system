/** Map a saved record onto edit-form controls. Empty string means the select stays blank. */

export function idOrEmpty(value) {
  if (value == null || value === "") return "";
  return String(value);
}

export function studentFormFromRecord(person) {
  if (!person) return null;
  return {
    student_number: person.student_number ?? "",
    first_name: person.first_name ?? "",
    last_name: person.last_name ?? "",
    email: person.email || "",
    class_name: person.class_name || "",
    department_id: idOrEmpty(person.department_id),
    program_id: idOrEmpty(person.program_id),
    is_active: person.is_active !== false,
  };
}

/** Fill selects that were cleared before department and program options arrived. */
export function mergeLoadedSelects(form, record) {
  const loaded = studentFormFromRecord(record);
  const current = form || loaded;
  return {
    ...current,
    department_id: current.department_id || loaded.department_id,
    program_id: current.program_id || loaded.program_id,
    class_name: current.class_name || loaded.class_name,
  };
}

export function programsForStudent(programs, departmentId, programId) {
  const rows = Array.isArray(programs) ? programs : [];
  return rows.filter((item) => {
    if (programId && String(item.id) === String(programId)) return true;
    if (!departmentId) return true;
    return String(item.department_id) === String(departmentId);
  });
}

export function departmentsForStudent(departments, departmentId) {
  const rows = Array.isArray(departments) ? departments : [];
  return rows.filter((item) => item.is_active !== false || String(item.id) === String(departmentId));
}

export function recordForm(blank, row, fields) {
  const next = { ...blank };
  const keys = fields ? fields.map((field) => field.key) : Object.keys(blank);
  keys.forEach((key) => {
    const value = row?.[key];
    if (key === "is_active") {
      if (value == null) next[key] = blank[key] ?? "";
      else next[key] = value === true || value === "true" ? "true" : "false";
      return;
    }
    next[key] = value == null ? "" : String(value);
  });
  return next;
}

export function linkForm(row, keys) {
  const next = { id: row?.id ?? null };
  keys.forEach((key) => {
    next[key] = idOrEmpty(row?.[key]);
  });
  return next;
}

export function timetableForm(item) {
  return {
    id: item.id,
    course_id: idOrEmpty(item.course_id),
    school_class_id: idOrEmpty(item.school_class_id),
    teacher_user_id: idOrEmpty(item.teacher_user_id),
    day_of_week: item.day_of_week == null ? "0" : String(item.day_of_week),
    start_time: item.start_time == null ? "" : String(item.start_time).slice(0, 5),
    end_time: item.end_time == null ? "" : String(item.end_time).slice(0, 5),
  };
}

export function deviceForm(device, classId) {
  const fromDevice = idOrEmpty(device?.school_class_id);
  const fallback = idOrEmpty(classId);
  const code = device?.school_class_code ? String(device.school_class_code) : "";
  const name = device?.school_class_name ? String(device.school_class_name) : "";
  return {
    id: device.id,
    device_id: device.device_id || "",
    name: device.name || "",
    school_class_id: fromDevice || fallback,
    school_class_label: code && name ? `${code} · ${name}` : code || name,
    classroom_id: idOrEmpty(device.classroom_id),
    device_mode: device.device_mode || "physical",
    camera_capture_url: device.camera_capture_url || "",
    is_active: Boolean(device.is_active),
  };
}

export function cardForm(card) {
  const number = card?.student_number || "";
  const name = card?.student_name || "";
  return {
    id: card.id,
    card_uid: card.card_uid || "",
    student_id: idOrEmpty(card.student_id),
    student_label: number && name ? `${number} · ${name}` : number || name,
    is_active: Boolean(card.is_active),
  };
}

export function rowsForSelect(rows, selectedId) {
  const list = Array.isArray(rows) ? rows : [];
  const visible = list.filter((item) => item.is_active !== false || String(item.id) === String(selectedId));
  if (selectedId != null && selectedId !== "" && !visible.some((item) => String(item.id) === String(selectedId))) {
    return [...visible, { id: selectedId, is_active: true, _placeholder: true }];
  }
  return visible;
}
