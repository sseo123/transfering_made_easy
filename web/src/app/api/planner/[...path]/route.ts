import { NextRequest, NextResponse } from "next/server";
import { plannerFetch, PlannerError } from "@/lib/planner";
import { readVisitor, rememberVisitor } from "@/lib/visitor";

/** Everything the website may ask the API for. Anything else stops here. */
const ROUTES: Record<string, string[]> = {
  GET: ["limits", "years", "colleges", "universities", "majors", "downloads"],
  POST: ["plan", "downloads"],
};

async function answer(request: NextRequest, context: { params: Promise<{ path: string[] }> }) {
  const route = (await context.params).path.join("/");
  if (!ROUTES[request.method]?.includes(route)) {
    return NextResponse.json({ message: "Unknown planner request." }, { status: 404 });
  }
  const visitor = readVisitor(request);
  const response = await forward(`/${route}${request.nextUrl.search}`, request, visitor);
  rememberVisitor(response, visitor);
  return response;
}

async function forward(path: string, request: NextRequest, visitor: ReturnType<typeof readVisitor>) {
  try {
    const init = request.method === "POST" ? { method: "POST", body: await request.text() } : undefined;
    return NextResponse.json(await plannerFetch(path, visitor, init));
  } catch (error) {
    if (!(error instanceof PlannerError)) throw error;
    return NextResponse.json({ message: error.message, retry_after: error.retryAfter }, { status: error.status });
  }
}

export { answer as GET, answer as POST };
