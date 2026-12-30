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
