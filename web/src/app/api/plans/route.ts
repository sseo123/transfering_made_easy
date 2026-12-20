import { NextResponse } from "next/server";
import { auth } from "@/auth";
import { prisma } from "@/lib/prisma";

export async function GET() {
  const session = await auth();
  if (!session?.user?.id) return NextResponse.json({ message: "Sign in required." }, { status: 401 });
  const plans = await prisma.plan.findMany({
    where: { userId: session.user.id },
    orderBy: { updatedAt: "desc" },
    select: { id: true, title: true, updatedAt: true, createdAt: true },
  });
  return NextResponse.json({ plans });
}

export async function POST(request: Request) {
  const session = await auth();
  if (!session?.user?.id) return NextResponse.json({ message: "Sign in required." }, { status: 401 });
  const body = await request.json().catch(() => ({}));
  if (!body.plan || !body.inputs) {
    return NextResponse.json({ message: "A plan and its search are required." }, { status: 400 });
  }
  const targets = (body.plan.targets || []) as { tag: string; major: string }[];
  const title = `${body.plan.college} → ${targets.map((target) => target.tag).join(", ")}`;
  const plan = await prisma.plan.create({
    data: {
      userId: session.user.id,
      title,
      inputs: JSON.stringify(body.inputs),
      data: JSON.stringify(body.plan),
      choices: JSON.stringify(body.choices || {}),
    },
  });
  return NextResponse.json({ id: plan.id });
}
