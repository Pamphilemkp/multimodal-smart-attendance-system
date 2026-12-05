"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { api } from "../../../../lib/api";
import { useSession } from "../../../../components/Session";
import { Banner, Button, Field, Panel, TextInput } from "../../../../components/ui";

export default function StudentDetailPage() {
  const params = useParams();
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

  async function load() {
    const [person, status] = await Promise.all([
      api(`/api/v1/students/${params.id}`),
      api(`/api/v1/students/${params.id}/face/status`),
    ]);
    setStudent(person);
    setFace(status);
  }

  useEffect(() => {
    Promise.all([
      api(`/api/v1/students/${params.id}`),
      api(`/api/v1/students/${params.id}/face/status`),
    ])
      .then(([person, status]) => {
        setStudent(person);
        setFace(status);
      })
      .catch((err) => setError(err.message));
  }, [params.id]);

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
      setNotice("Face template stored. The photo was not kept.");
      setConsent(false);
      setFile(null);
      await load();
    } catch (err) {
      setError(err.message);
    }
  }

  async function removeFace() {
    if (!window.confirm("Delete enrolled templates and revoke attendance-verification consent?")) return;
    try {
      await api(`/api/v1/students/${params.id}/face`, { method: "DELETE" });
      setNotice("Enrollment deleted.");
      await load();
    } catch (err) {
      setError(err.message);
    }
  }

  if (!student) return <p className="text-sm text-slate-500">Loading student…</p>;

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-semibold" dir="ltr">{student.first_name} {student.last_name}</h1>
        <p className="text-sm text-slate-500" dir="ltr">{student.student_number} · {student.class_name} · {student.is_active ? "Active" : "Inactive"}</p>
      </div>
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
        <Panel title="Face enrollment">
          <p className="mb-2 text-sm text-slate-600">
            {face?.enrolled ? `${face.active_template_count} active template(s)` : "Not enrolled"}
            {face?.consent_active ? " · consent recorded" : " · no active consent"}
          </p>
          <p className="mb-3 text-sm text-slate-500">Purpose is fixed: attendance verification only. The image is checked and discarded.</p>
          {admin && (
            <form className="space-y-3" onSubmit={enroll}>
              <Field label="JPEG or PNG">
                <input type="file" accept="image/jpeg,image/png" onChange={(event) => setFile(event.target.files?.[0] || null)} />
              </Field>
              <label className="flex items-start gap-2 text-sm">
                <input type="checkbox" checked={consent} onChange={(event) => setConsent(event.target.checked)} />
                I confirm this enrollment is authorized for attendance verification and can be revoked.
              </label>
              <div className="flex gap-2">
                <Button type="submit">Enroll</Button>
                {face?.enrolled && <Button type="button" tone="danger" onClick={removeFace}>Delete enrollment</Button>}
              </div>
            </form>
          )}
        </Panel>
      </div>
    </div>
  );
}
