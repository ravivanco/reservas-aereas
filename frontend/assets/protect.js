import { getToken, clearSession } from "./auth.js";

// Protége páginas que requieren sesión: redirige a login si no hay token
export function requireAuth(){
  const t = getToken();
  if(!t){ location.href = "./login.html"; }
}

// Helper para añadir Authorization automáticamente
export function authHeaders(){
  const t = getToken();
  if(!t) return {};
  return { "Authorization": `Bearer ${t}` };
}

// Salir
export function logout(){ clearSession(); location.href = "./login.html"; }