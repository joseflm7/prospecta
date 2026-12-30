import { useEffect, useRef, useState } from 'react'
import { del, get, post, put } from '../api.js'
import { Aviso, Cargando } from '../comunes.jsx'

const CANALES = { whatsapp: 'WhatsApp · primer mensaje', seguimiento: 'WhatsApp · seguimiento', respuesta: 'WhatsApp · cuando contestan', correo: 'Correo' }
const VACIA = { canal: 'whatsapp', nombre: '', asunto: '', cuerpo: '', activa: true }

function Editor({ inicial, variables, alGuardar, alCancelar }) {
  const [p, setP] = useState(inicial)
  const [vista, setVista] = useState(null)
  const [error, setError] = useState('')
  const area = useRef(null)
  const cambia = (k, v) => setP(x => ({ ...x, [k]: v }))

  useEffect(() => {
    const t = setTimeout(() => {
      if (p.cuerpo.trim()) post('/api/plantillas/vista', { asunto: p.asunto, cuerpo: p.cuerpo }).then(setVista).catch(() => {})
    }, 300)
    return () => clearTimeout(t)
  }, [p.asunto, p.cuerpo])

  function inserta(v) {
    const el = area.current
    const pos = el ? el.selectionStart : p.cuerpo.length
    const nuevo = p.cuerpo.slice(0, pos) + `{${v}}` + p.cuerpo.slice(pos)
    cambia('cuerpo', nuevo)
    requestAnimationFrame(() => { el?.focus(); el?.setSelectionRange(pos + v.length + 2, pos + v.length + 2) })
  }

  async function guarda(e) {
    e.preventDefault()
    setError('')
    try {
      if (p.id) await put(`/api/plantillas/${p.id}`, p)
      else await post('/api/plantillas', p)
      alGuardar()
    } catch (err) { setError(err.message) }
  }

  return (
    <form className="tarjeta form" onSubmit={guarda}>
      <div className="fila">
        <label>Tipo
          <select value={p.canal} onChange={e => cambia('canal', e.target.value)}>
            {Object.entries(CANALES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </label>
        <label>Nombre<input value={p.nombre} onChange={e => cambia('nombre', e.target.value)} required maxLength={60} /></label>
      </div>
      {p.canal === 'correo' && <label>Asunto<input value={p.asunto} onChange={e => cambia('asunto', e.target.value)} required maxLength={160} /></label>}
      <label>Texto
        <textarea ref={area} rows={9} value={p.cuerpo} onChange={e => cambia('cuerpo', e.target.value)} required minLength={10} />
      </label>
      <div>
        <span className="etq">Insertar dato</span>
        <span className="chips">
          {Object.entries(variables).map(([k, v]) => <button type="button" key={k} className="chip boton" title={v} onClick={() => inserta(k)}>{`{${k}}`}</button>)}
        </span>
      </div>
      <label className="check"><input type="checkbox" checked={p.activa} onChange={e => cambia('activa', e.target.checked)} /> Activa (se usa al armar mensajes)</label>
      {vista && (
        <div className="vista">
          <span className="etq">Así se vería para {vista.negocio}</span>
          {p.canal === 'correo' && <p><strong>Asunto:</strong> {vista.asunto}</p>}
          <p className="burbuja">{vista.texto}</p>
        </div>
      )}
      <Aviso tipo="error">{error}</Aviso>
      <div className="botones">
        <button className="btn">Guardar</button>
        <button type="button" className="btn sec" onClick={alCancelar}>Cancelar</button>
      </div>
    </form>
  )
}

export default function Plantillas() {
  const [lista, setLista] = useState(null)
  const [variables, setVariables] = useState({})
  const [editando, setEditando] = useState(null)
  const [error, setError] = useState('')

  const carga = () => get('/api/plantillas').then(setLista).catch(e => setError(e.message))
  useEffect(() => { carga(); get('/api/giros').then(g => setVariables(g.variables)) }, [])

  async function borra(p) {
    if (!window.confirm(`¿Borrar la plantilla "${p.nombre}"?`)) return
    await del(`/api/plantillas/${p.id}`).catch(e => setError(e.message))
    carga()
  }

  if (!lista) return <Cargando />
  return (
    <section className="angosto">
      <div className="titulo-acciones">
        <h1>Mensajes</h1>
        {!editando && <button className="btn chico" onClick={() => setEditando(VACIA)}>Nueva plantilla</button>}
      </div>
      <p className="sub">Si tienes varias plantillas activas del mismo tipo, Prospecta las reparte entre los negocios para que no todos reciban el mismo texto. Los datos entre llaves se llenan solos con la información de cada negocio.</p>
      <Aviso tipo="error">{error}</Aviso>
      {editando && <Editor inicial={editando} variables={variables} alCancelar={() => setEditando(null)}
                           alGuardar={() => { setEditando(null); carga() }} />}
      {!editando && Object.entries(CANALES).map(([canal, titulo]) => (
        <div key={canal}>
          <h2 className="seccion">{titulo}</h2>
          {lista.filter(p => p.canal === canal).length === 0 && <p className="vacio">Sin plantillas.</p>}
          {lista.filter(p => p.canal === canal).map(p => (
            <div key={p.id} className={`tarjeta plantilla ${p.activa ? '' : 'inactiva'}`}>
              <div className="titulo-acciones">
                <h3>{p.nombre} {!p.activa && <small>(inactiva)</small>}</h3>
                <span className="botones-chicos">
                  <button className="btn sec chico" onClick={() => setEditando(p)}>Editar</button>
                  <button className="btn sec chico" onClick={() => borra(p)}>Borrar</button>
                </span>
              </div>
              {p.asunto && <p><strong>Asunto:</strong> {p.asunto}</p>}
              <p className="texto-plantilla">{p.cuerpo}</p>
            </div>
          ))}
        </div>
      ))}
    </section>
  )
}
