// assets/app.js
import { API_BASE } from "./config.js";
import { authHeaders } from "./protect.js";
import { clearSession } from "./auth.js";

function handleAuthError(r, j) {
  if (r.status === 401 || (j && j.detail === "Token inválido")) {
    clearSession();
    alert("Tu sesión expiró. Vuelve a iniciar sesión.");
    location.href = "./login.html";
    return true;
  }
  return false;
}

export async function createBooking(payload){
  const r = await fetch(`${API_BASE}/bookings`,{
    method:"POST",
    headers:{ "Content-Type":"application/json", ...authHeaders() },
    body: JSON.stringify(payload)
  });
  const j = await r.json();
  if (handleAuthError(r, j)) return;
  if(!r.ok) throw new Error(j.detail || JSON.stringify(j));
  return j;
}

export async function listBookings(){
  const r = await fetch(`${API_BASE}/bookings`,{ headers: { ...authHeaders() }});
  const j = await r.json();
  if (handleAuthError(r, j)) return [];
  if(!r.ok) throw new Error(j.detail || JSON.stringify(j));
  return j.items || [];
}
