import { redirect } from "next/navigation";
import { auth } from "@/auth";
import { prisma } from "@/lib/prisma";
import { PlanView } from "@/components/PlanView";
import { PlanData, Choices } from "@/lib/plan-model";

export default async function PlanPage({ params }: { params: Promise<{ id: string }> }) {
  const session = await auth();
  if (!session?.user?.id) redirect("/login");
  const { id } = await params;
  const saved = await prisma.plan.findFirst({ where: { id, userId: session.user.id } });
  if (!saved) redirect("/plans");
  return (
    <PlanView
      planId={saved.id}
      plan={JSON.parse(saved.data) as PlanData}
      initialChoices={JSON.parse(saved.choices || "{}") as Choices}
      userName={session.user.name || session.user.email || "Account"}
    />
  );
}
