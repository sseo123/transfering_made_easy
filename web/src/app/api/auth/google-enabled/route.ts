import { NextResponse } from "next/server";
import { googleEnabled } from "@/auth";

export async function GET() {
  return NextResponse.json({ enabled: googleEnabled() });
}
