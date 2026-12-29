import { useEffect, useState } from "react";
import { useMyConsultantProfile, useUpdateConsultantProfile } from "../api/consultants.js";
import { errorMessage } from "../lib/apiClient.js";
import EmptyState from "../components/ui/EmptyState.jsx";
import Icon from "../components/ui/Icon.jsx";
import Spinner from "../components/ui/Spinner.jsx";

const UPLOADS = [
  {
    field: "cv_file",
    urlField: "cv_url",
    label: "Curriculum vitae (CV)",
    hint: "Your current CV — PDF or Word document, up to 10 MB.",
  },
  {
    field: "experience_file",
    urlField: "experience_url",
    label: "Work experience",
    hint: "Portfolio, project list or reference letters — up to 10 MB.",
  },
  {
    field: "license_file",
    urlField: "license_url",
    label: "Professional license",
    hint: "License or certificate scan — up to 10 MB.",
  },
];

export default function ConsultantProfile() {
  const { data: profile, isLoading, isError, refetch } = useMyConsultantProfile();
  const update = useUpdateConsultantProfile();
  const [form, setForm] = useState({
    specialization: "",
    years_of_experience: 0,
    license_number: "",
    bio: "",
  });
  const [files, setFiles] = useState({ cv_file: null, experience_file: null, license_file: null });
  const [inputKey, setInputKey] = useState(0);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    if (!profile) return;
    setForm({
      specialization: profile.specialization || "",
      years_of_experience: profile.years_of_experience ?? 0,
      license_number: profile.license_number || "",
      bio: profile.bio || "",
    });
  }, [profile]);

  async function save(event) {
    event.preventDefault();
    setError("");
    setMessage("");
    const payload = new FormData();
    payload.append("specialization", form.specialization);
    payload.append("years_of_experience", form.years_of_experience || 0);
    payload.append("license_number", form.license_number);
    payload.append("bio", form.bio);
    Object.entries(files).forEach(([key, file]) => {
      if (file) payload.append(key, file);
    });
    try {
      await update.mutateAsync(payload);
      setFiles({ cv_file: null, experience_file: null, license_file: null });
      setInputKey((value) => value + 1);
      setMessage("Your consultant profile was saved. Clients can now see your details and documents.");
    } catch (err) {
      setError(errorMessage(err, "Could not save your consultant profile."));
    }
  }

  if (isLoading) {
    return (
      <div className="flex h-48 items-center justify-center text-brand">
        <Spinner className="h-7 w-7" />
      </div>
    );
  }

  if (isError || !profile) {
    return (
      <EmptyState
        title="Consultant profile is unavailable"
        message="We couldn't load your consultant profile. Please try again."
        action={<button className="btn-primary mt-2" onClick={() => refetch()}>Try again</button>}
      />
    );
  }

  const setField = (key) => (event) => setForm((current) => ({ ...current, [key]: event.target.value }));

  return (
    <div className="space-y-6">
      <div className="page-header">
        <div>
          <h1 className="text-2xl font-semibold">Consultant profile</h1>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Clients browsing the consultant directory can view your details and download these documents.
          </p>
        </div>
      </div>

      <form onSubmit={save} className="card space-y-5">
        <h2 className="font-semibold">Profile details</h2>
        {error && <p role="alert" className="text-sm text-rose-600">{error}</p>}
        {message && <p role="status" className="text-sm text-emerald-600">{message}</p>}

        <div className="grid gap-4 sm:grid-cols-2">
          <label className="block">
            <span className="label">Specialization</span>
            <input
              className="input"
              maxLength={180}
              placeholder="e.g. Structural Engineering"
              value={form.specialization}
              onChange={setField("specialization")}
            />
          </label>
          <label className="block">
            <span className="label">Years of experience</span>
            <input
              className="input"
              type="number"
              min="0"
              max="100"
              value={form.years_of_experience}
              onChange={setField("years_of_experience")}
            />
          </label>
          <label className="block sm:col-span-2">
            <span className="label">License number</span>
            <input
              className="input"
              maxLength={100}
              placeholder="e.g. CONS-1200"
              value={form.license_number}
              onChange={setField("license_number")}
            />
          </label>
          <label className="block sm:col-span-2">
            <span className="label">Bio</span>
            <textarea
              className="input"
              rows={4}
              placeholder="Describe your expertise and the services you offer."
              value={form.bio}
              onChange={setField("bio")}
            />
          </label>
        </div>

        <div className="space-y-4 border-t border-slate-100 pt-5 dark:border-slate-700">
          <div>
            <h2 className="font-semibold">Documents</h2>
            <p className="text-sm text-slate-500 dark:text-slate-400">
              Upload your CV, experience and license. Choose a new file to replace an existing one.
            </p>
          </div>
          <div className="grid gap-4 lg:grid-cols-3">
            {UPLOADS.map((upload) => (
              <div key={upload.field} className="rounded-xl border border-slate-200 p-4 dark:border-slate-700">
                <label className="block">
                  <span className="label">{upload.label}</span>
                  <input
                    key={`${upload.field}-${inputKey}`}
                    className="input"
                    type="file"
                    accept=".pdf,.doc,.docx,image/png,image/jpeg,image/webp"
                    onChange={(event) =>
                      setFiles((current) => ({
                        ...current,
                        [upload.field]: event.target.files?.[0] || null,
                      }))
                    }
                  />
                </label>
                <p className="mt-2 text-xs text-slate-500 dark:text-slate-400">{upload.hint}</p>
                {profile[upload.urlField] ? (
                  <a
                    href={profile[upload.urlField]}
                    target="_blank"
                    rel="noreferrer"
                    className="mt-3 inline-flex items-center gap-1.5 text-sm font-medium text-brand hover:underline dark:text-gold"
                  >
                    <Icon name="document" className="h-4 w-4" />
                    View uploaded file
                  </a>
                ) : (
                  <p className="mt-3 text-xs text-slate-400">No file uploaded yet.</p>
                )}
              </div>
            ))}
          </div>
        </div>

        <button type="submit" className="btn-primary" disabled={update.isPending}>
          {update.isPending ? "Saving..." : "Save consultant profile"}
        </button>
      </form>
    </div>
  );
}
