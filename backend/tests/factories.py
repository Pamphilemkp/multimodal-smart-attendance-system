"""Helpers that build a class, a course, and one open attendance session."""

from tests.conftest import attendance_count, post


def open_manual_session(client, classroom_id, student_ids, code="Y10", expect_empty=True):
    group = post(client, "/api/v1/school-classes", json={"name": f"Year {code}", "code": code})
    assert group.status_code == 201, group.text
    course = post(client, "/api/v1/courses", json={"name": "Mathematics", "code": f"MATH-{code}"})
    assert course.status_code == 201, course.text
    for student_id in student_ids:
        assigned = post(client, f"/api/v1/school-classes/{group.json()['id']}/students", json={"student_id": student_id})
        assert assigned.status_code == 201, assigned.text
        enrolled = post(
            client,
            f"/api/v1/courses/{course.json()['id']}/enrollments",
            json={"student_id": student_id, "school_class_id": group.json()["id"]},
        )
        assert enrolled.status_code == 201, enrolled.text
    opened = post(
        client,
        "/api/v1/attendance-sessions/open",
        json={
            "course_id": course.json()["id"],
            "school_class_id": group.json()["id"],
            "classroom_id": classroom_id,
            "start_time": "08:00:00",
            "end_time": "08:45:00",
            "manual_reason": "Automated test session for this class",
        },
    )
    assert opened.status_code == 200, opened.text
    assert opened.json()["status"] == "open"
    if expect_empty:
        assert attendance_count() == 0
    return {
        "school_class": group.json(),
        "course": course.json(),
        "session": opened.json(),
    }
