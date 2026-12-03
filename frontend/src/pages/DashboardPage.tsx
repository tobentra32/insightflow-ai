
import DashboardLayout from "../components/DashboardLayout";

export default function DashboardPage() {
  return (
    <DashboardLayout title="Overview">
      <section>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">
          Welcome to InsightFlow AI.
        </h1>

        <p className="mt-2 text-sm text-slate-500">
          Here's an overview of your logistics workspace.
        </p>
      </section>

      <section className="grid gap-5 sm:grid-cols-2 xl:grid-cols-4">
        {[
          {
            label: "Total Datasets",
            value: "—",
            description: "Uploaded workbooks and files",
          },
          {
            label: "Shipments",
            value: "—",
            description: "Tracked shipments",
          },
          {
            label: "BL Verifications",
            value: "—",
            description: "Documents reviewed",
          },
          {
            label: "Pending Reviews",
            value: "—",
            description: "Items requiring attention",
          },
        ].map((item) => (
          <div
            key={item.label}
            className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
          >
            <p className="text-sm font-medium text-slate-500">
              {item.label}
            </p>

            <p className="mt-4 text-3xl font-bold text-slate-900">
              {item.value}
            </p>

            <p className="mt-2 text-xs text-slate-400">
              {item.description}
            </p>
          </div>
        ))}
      </section>

      <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm sm:p-8">
        <h2 className="text-lg font-bold text-slate-900">
          Your workspace
        </h2>

        <p className="mt-1 text-sm text-slate-500">
          Your datasets, verification activity and shipment intelligence
          will appear here.
        </p>

        <div className="mt-8 grid gap-4 md:grid-cols-3">
          <div className="rounded-lg bg-slate-50 p-5">
            <p className="text-sm font-semibold text-slate-800">
              Data Management
            </p>

            <p className="mt-2 text-sm leading-6 text-slate-500">
              Upload, explore, clean and manage operational datasets.
            </p>
          </div>

          <div className="rounded-lg bg-slate-50 p-5">
            <p className="text-sm font-semibold text-slate-800">
              BL Verification
            </p>

            <p className="mt-2 text-sm leading-6 text-slate-500">
              Compare draft Bills of Lading against shipment records.
            </p>
          </div>

          <div className="rounded-lg bg-slate-50 p-5">
            <p className="text-sm font-semibold text-slate-800">
              Shipment Intelligence
            </p>

            <p className="mt-2 text-sm leading-6 text-slate-500">
              Monitor shipment progress and identify operational risks.
            </p>
          </div>
        </div>
      </section>
    </DashboardLayout>
  );
}
