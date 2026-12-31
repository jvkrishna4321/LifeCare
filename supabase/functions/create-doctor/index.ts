const base = Deno.env.get("SUPABASE_URL")!;
const anon = Deno.env.get("SUPABASE_ANON_KEY")!;
const fail = (status: number, error: string) => Response.json({error}, {status});

Deno.serve(async (req) => {
  if (req.method !== "POST") return fail(405, "POST required");
  const authorization = req.headers.get("authorization");
  if (!authorization) return fail(401, "Sign in required");
  try {
    const headers = {apikey: anon, authorization};
    const user = await fetch(base + "/auth/v1/user", {headers});
    if (!user.ok) return fail(401, "Sign in required");
    const {id} = await user.json();
    const check = await fetch(base + "/rest/v1/rpc/can_create_doctor", {headers});
    if (!check.ok) return fail(503, "Check database migrations");
    if (!id || await check.json() !== true) return fail(403, "Administrator required");

    const {email,password,name,specialization,department,fee,active,days,start,end,minutes} = await req.json();
    const validTime = (v: string) => /^([01]\d|2[0-3]):[0-5]\d$/.test(v);
    if (![name,specialization,email,department,start,end,password].every(v => typeof v === "string" && v.trim()) ||
        name.length > 120 || password.length < 12 || !/^\d{1,10}(\.\d{1,2})?$/.test(fee) ||
        typeof active !== "boolean" || !validTime(start) || !validTime(end) || start >= end ||
        !Array.isArray(days) || !days.length || new Set(days).size !== days.length ||
        !days.every(d => Number.isInteger(d) && d >= 1 && d <= 7) ||
        !Number.isInteger(minutes) || minutes < 5 || minutes > 120) return fail(400, "Invalid doctor details");

    const key = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!;
    const result = await fetch(base + "/auth/v1/admin/users", {
      method: "POST",
      headers: {apikey: key, authorization: "Bearer " + key, "content-type": "application/json"},
      body: JSON.stringify({
        email, password, email_confirm: true, user_metadata: {full_name: name},
        app_metadata: {lifecare_doctor: {actor: id, specialization, department, fee, active, days, start, end, minutes}},
      }),
    });
    if (!result.ok) {
      const error = await result.json();
      if (["email_exists","user_already_exists"].includes(error.error_code)) return fail(409,"Email already registered");
      return fail(422, "Could not create doctor");
    }
    return Response.json({created:true});
  } catch {
    return fail(500, "Provisioning unavailable");
  }
});
