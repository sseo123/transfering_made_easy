import { NextResponse } from "next/server";
import { auth } from "@/auth";
import { prisma } from "@/lib/prisma";

async function owned(id: string, userId: string) {
  return prisma.plan.findFirst({ where: { id, userId } });
}

export async function GET(_request: Request, context: { params: Promise<{ id: string }> }) {
  const session = await auth();
  if (!session?.user?.id) return NextResponse.json({ message: "Sign in required." }, { status: 401 });
  const { id } = await context.params;
  const plan = await owned(id, session.user.id);
  if (!plan) return NextResponse.json({ message: "Plan not found." }, { status: 404 });
  return NextResponse.json({
    id: plan.id,
    title: plan.title,
    inputs: JSON.parse(plan.inputs),
    plan: JSON.parse(plan.data),
    choices: JSON.parse(plan.choices || "{}"),
  });
}

export async function PATCH(request: Request, context: { params: Promise<{ id: string }> }) {
  const session = await auth();
  if (!session?.user?.id) return NextResponse.json({ message: "Sign in required." }, { status: 401 });
  const { id } = await context.params;
  const plan = await owned(id, session.user.id);
  if (!plan) return NextResponse.json({ message: "Plan not found." }, { status: 404 });
  const body = await request.json().catch(() => ({}));
  await prisma.plan.update({
    where: { id: plan.id },
    data: { choices: JSON.stringify(body.choices || {}) },
  });
  return NextResponse.json({ ok: true });
}

export async function DELETE(_request: Request, context: { params: Promise<{ id: string }> }) {
  const session = await auth();
  if (!session?.user?.id) return NextResponse.json({ message: "Sign in required." }, { status: 401 });
  const { id } = await context.params;
  const plan = await owned(id, session.user.id);
  if (!plan) return NextResponse.json({ message: "Plan not found." }, { status: 404 });
  await prisma.plan.delete({ where: { id: plan.id } });
  return NextResponse.json({ ok: true });
}
