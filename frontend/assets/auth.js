import { API_BASE } from "./config.js";

const TOKEN_KEY = "jwt";
const EMAIL_KEY = "email";

export function getToken(){ return localStorage.getItem(TOKEN_KEY); }
export function getEmail(){ return localStorage.getItem(EMAIL_KEY); }
export function setSession(token, email){ localStorage.setItem(TOKEN_KEY, token); localStorage.setItem(EMAIL_KEY, email); }
export function clearSession(){ localStorage.removeItem(TOKEN_KEY); localStorage.removeItem(EMAIL_KEY); }

export async function login(email, password){
  const r = await fetch(`${API_BASE}/auth/login`,{
    method:"POST", headers:{"Content-Type":"application/json"},
    body: JSON.stringify({ email, password })
  });
  const j = await r.json();
  if(!r.ok) throw new Error(j.detail || JSON.stringify(j));
  setSession(j.access_token, email);
  return j;
}

export async function register(email, password){
  const r = await fetch(`${API_BASE}/auth/register`,{
    method:"POST", headers:{"Content-Type":"application/json"},
    body: JSON.stringify({ email, password })
  });
  const j = await r.json();
  if(!r.ok) throw new Error(j.detail || JSON.stringify(j));
  return j;
}