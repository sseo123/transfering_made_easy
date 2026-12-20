import Link from "next/link";
import { redirect } from "next/navigation";
import { auth } from "@/auth";
import { prisma } from "@/lib/prisma";
import { APP_NAME } from "@/lib/app";
import { DeletePlanButton } from "@/components/DeletePlanButton";

export default async function PlansPage() {
  const session = await auth();
  if (!session?.user?.id) redirect("/login");
  const plans = await prisma.plan.findMany({
    where: { userId: session.user.id },
    orderBy: { updatedAt: "desc" },
  });
  return (
    <main className="mx-auto max-w-2xl px-6 py-12">
      <div className="flex items-center justify-between">
        <Link href="/" className="text-sm font-medium">
          {APP_NAME}
        </Link>
        <Link href="/" className="text-sm underline">
          New plan
        </Link>
      </div>
      <h1 className="mt-8 text-3xl font-medium">My plans</h1>
      <ul className="mt-6 divide-y divide-neutral-200 border border-neutral-200">
        {plans.length === 0 && <li className="px-4 py-6 text-sm text-neutral-500">No saved plans yet.</li>}
        {plans.map((plan) => (
          <li key={plan.id} className="flex items-center justify-between px-4 py-4">
            <div>
              <Link href={`/plans/${plan.id}`} className="text-sm font-medium underline">
                {plan.title}
              </Link>
              <p className="text-xs text-neutral-500">{plan.updatedAt.toLocaleString()}</p>
            </div>
            <DeletePlanButton id={plan.id} />
          </li>
        ))}
      </ul>
    </main>
  );
}
