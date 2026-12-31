// Llamadas a la API local. Las que cambian datos llevan la cabecera X-Prospecta (protección contra CSRF).
export async function api(ruta, { metodo = 'GET', datos } = {}) {
  const r = await fetch(ruta, {
    method: metodo,
    headers: {
      ...(datos !== undefined ? { 'Content-Type': 'application/json' } : {}),
      ...(metodo !== 'GET' ? { 'X-Prospecta': '1' } : {}),
    },
    body: datos !== undefined ? JSON.stringify(datos) : undefined,
  })
  if (!r.ok) {
    let mensaje = `Error ${r.status}`
    try {
      const j = await r.json()
      if (typeof j.detail === 'string') mensaje = j.detail
      else if (Array.isArray(j.detail)) mensaje = j.detail.map(d => d.msg).join('. ')
    } catch { /* sin cuerpo */ }
    throw new Error(mensaje)
  }
  return r.json()
}

export const get = ruta => api(ruta)
export const post = (ruta, datos = {}) => api(ruta, { metodo: 'POST', datos })
export const put = (ruta, datos) => api(ruta, { metodo: 'PUT', datos })
export const patch = (ruta, datos) => api(ruta, { metodo: 'PATCH', datos })
export const del = ruta => api(ruta, { metodo: 'DELETE' })

export const ESTADOS = {
  nuevo: { texto: 'Nuevo', clase: 'e-nuevo' },
  contactado: { texto: 'Contactado', clase: 'e-cont' },
  respondio: { texto: 'Respondió', clase: 'e-resp' },
  interesado: { texto: 'Interesado', clase: 'e-int' },
  cliente: { texto: 'Cliente', clase: 'e-cli' },
  no_interesado: { texto: 'No le interesó', clase: 'e-no' },
  sin_respuesta: { texto: 'No contestó', clase: 'e-gris' },
  sin_whatsapp: { texto: 'Sin WhatsApp', clase: 'e-gris' },
  no_contactar: { texto: 'No contactar', clase: 'e-bloq' },
}

export const ARCHIVADOS = ['no_interesado', 'sin_respuesta', 'sin_whatsapp', 'no_contactar']

export const telLindo = t => (t && t.length === 10 ? `${t.slice(0, 3)} ${t.slice(3, 6)} ${t.slice(6)}` : t || '')

export const fechaHora = iso => {
  if (!iso) return ''
  const f = new Date(iso)
  return f.toLocaleString('es-MX', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
}

// Cómo abrir WhatsApp: en WhatsApp Web (misma pestaña cada vez), en la app de escritorio o con wa.me
export const MODOS_WHATSAPP = {
  web: 'WhatsApp Web',
  app: 'App de WhatsApp en esta computadora',
  wame: 'Enlace wa.me (pregunta cada vez)',
}
export function modoWhatsapp() {
  try { return localStorage.getItem('modo_whatsapp') || 'web' } catch { return 'web' }
}
export function guardaModoWhatsapp(m) {
  try { localStorage.setItem('modo_whatsapp', m) } catch { /* sin almacenamiento */ }
}
export function enlaceWhatsapp(tel, texto, modo = modoWhatsapp()) {
  const t = encodeURIComponent(texto || '')
  if (modo === 'app') return `whatsapp://send?phone=52${tel}&text=${t}`
  if (modo === 'wame') return `https://wa.me/52${tel}?text=${t}`
  return `https://web.whatsapp.com/send?phone=52${tel}&text=${t}`
}
export function abreWhatsapp(tel, texto) {
  const modo = modoWhatsapp()
  const url = enlaceWhatsapp(tel, texto, modo)
  if (modo === 'app') window.location.href = url
  else {
    const w = window.open(url, 'prospecta-whatsapp')    // reutiliza la misma pestaña
    if (w) w.opener = null
  }
}
