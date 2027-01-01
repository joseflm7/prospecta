import { ESTADOS } from './api.js'

export function Estado({ e }) {
  const d = ESTADOS[e] || { texto: e, clase: '' }
  return <span className={`estado ${d.clase}`}>{d.texto}</span>
}

export function Faltantes({ lista, max = 5 }) {
  if (!lista?.length) return <span className="chip ok">Perfil completo</span>
  return (
    <span className="chips">
      {lista.slice(0, max).map(f => <span key={f.clave} className={`chip ${f.peso >= 20 ? 'fuerte' : ''}`}>{f.texto}</span>)}
    </span>
  )
}

export function Puntaje({ n }) {
  const nivel = n >= 50 ? 'alto' : n >= 25 ? 'medio' : 'bajo'
  return <span className={`puntaje ${nivel}`} title="Qué tanto necesita tus servicios (0 a 100)">{n}</span>
}

export function Aviso({ tipo = '', children }) {
  if (!children) return null
  return <div className={`aviso ${tipo}`} role={tipo === 'error' ? 'alert' : 'status'}>{children}</div>
}

export function Cargando() {
  return <p className="cargando">Cargando…</p>
}

const NIVEL = {
  alta: { texto: 'Alta', clase: 'p-alta', ayuda: 'Se parece a los negocios que más te contestan' },
  media: { texto: 'Media', clase: 'p-media', ayuda: 'Se parece a tu promedio de respuesta' },
  baja: { texto: 'Baja', clase: 'p-baja', ayuda: 'Se parece a los negocios que casi no te contestan' },
  'sin datos': { texto: 'Aún sin datos', clase: 'p-sin', ayuda: 'Se calcula cuando hayas contactado al menos 15 negocios' },
}

export function Probabilidad({ nivel, prob, motivos = [], corto = false }) {
  const d = NIVEL[nivel] || NIVEL['sin datos']
  const pct = nivel && nivel !== 'sin datos' && prob != null ? ` · ${Math.round(prob * 100)}%` : ''
  const porque = motivos.map(m => `${m.factor} "${m.valor}" ${m.sube ? 'sube' : 'baja'}`).join('; ')
  return (
    <span className={`prob ${d.clase}`} title={`${d.ayuda}${porque ? `. ${porque}.` : '.'}`}>
      {corto ? d.texto : <>Prob. de respuesta: <strong>{d.texto}{pct}</strong></>}
    </span>
  )
}
