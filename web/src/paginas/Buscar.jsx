import { useEffect, useState } from 'react'
import { get, post } from '../api.js'
import { Aviso } from '../comunes.jsx'

export default function Buscar() {
  const [giros, setGiros] = useState([])
  const [aj, setAj] = useState(null)
  const [f, setF] = useState({ giro: '', ciudad: '', fuente: 'osm', paginas: 3 })
  const [enviando, setEnviando] = useState(false)
  const [res, setRes] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    Promise.all([get('/api/giros'), get('/api/ajustes')]).then(([g, a]) => {
      setGiros(g.giros)
      setAj(a)
      setF(x => ({ ...x, ciudad: a.ciudad || '', fuente: a.google_clave_guardada ? 'google' : 'osm' }))
    }).catch(e => setError(e.message))
  }, [])

  const cambia = (k, v) => setF(x => ({ ...x, [k]: v }))

  async function busca(e) {
    e.preventDefault()
    setEnviando(true); setError(''); setRes(null)
    try {
      setRes(await post('/api/buscar', { ...f, paginas: Number(f.paginas) }))
    } catch (err) {
      setError(err.message)
    } finally {
      setEnviando(false)
    }
  }

  const sinClave = aj && !aj.google_clave_guardada
  return (
    <section className="angosto">
      <h1>Buscar negocios</h1>
      <p className="sub">Escribe el giro y la ciudad. Prospecta trae los negocios, revisa qué les falta y los ordena del que más necesita tus servicios al que menos.</p>
      <form className="tarjeta form" onSubmit={busca}>
        <div className="fila">
          <label>Giro
            <input list="giros" value={f.giro} onChange={e => cambia('giro', e.target.value)} required minLength={2}
                   placeholder="dentistas, taquerías, talleres…" />
            <datalist id="giros">{giros.map(g => <option key={g} value={g} />)}</datalist>
          </label>
          <label>Ciudad
            <input value={f.ciudad} onChange={e => cambia('ciudad', e.target.value)} required minLength={2}
                   placeholder="Tuxtepec, Oaxaca" />
          </label>
        </div>
        <fieldset>
          <legend>¿De dónde saco los negocios?</legend>
          <label className="opcion">
            <input type="radio" name="fuente" checked={f.fuente === 'google'} onChange={() => cambia('fuente', 'google')} />
            <span>
              <strong>Google Maps</strong>
              <small className="bloque">
                {aj?.google_tipo === 'completa'
                  ? 'Datos completos: teléfono, página web, horario, fotos y reseñas.'
                  : 'Clave demo: teléfono, página web y horario (sin fotos ni reseñas). Solo para pruebas, 100 consultas al día.'}
              </small>
            </span>
          </label>
          {f.fuente === 'google' && sinClave && <Aviso>Primero escribe tu clave de Google en <a href="#/ajustes">Ajustes</a>.</Aviso>}
          {f.fuente === 'google' && !sinClave && (
            <label className="en-linea">Páginas de resultados (20 negocios cada una; cada página es una consulta)
              <select value={f.paginas} onChange={e => cambia('paginas', e.target.value)}>
                <option value="1">1 página (hasta 20)</option>
                <option value="2">2 páginas (hasta 40)</option>
                <option value="3">3 páginas (hasta 60)</option>
              </select>
            </label>
          )}
          <label className="opcion">
            <input type="radio" name="fuente" checked={f.fuente === 'osm'} onChange={() => cambia('fuente', 'osm')} />
            <span>
              <strong>OpenStreetMap</strong>
              <small className="bloque">Gratis y sin límite diario. Trae teléfono, página web y a veces correo, pero en ciudades chicas tiene menos negocios.</small>
            </span>
          </label>
        </fieldset>
        <button className="btn grande" disabled={enviando || (f.fuente === 'google' && sinClave)}>
          {enviando ? 'Buscando… (puede tardar unos segundos)' : 'Buscar negocios'}
        </button>
      </form>
      <Aviso tipo="error">{error}</Aviso>
      {res && (
        <div className="tarjeta resultado" role="status">
          <h2>{res.nuevos ? `¡${res.nuevos} negocios nuevos!` : 'No hubo negocios nuevos'}</h2>
          <ul>
            <li>Encontrados: <strong>{res.encontrados}</strong></li>
            {res.repetidos > 0 && <li>Ya los tenías: {res.repetidos} (se actualizaron sus datos)</li>}
            {res.sin_telefono > 0 && <li>Sin teléfono válido: {res.sin_telefono} (no entran a la fila de WhatsApp)</li>}
            {res.cerrados > 0 && <li>Cerrados: {res.cerrados} (se ignoraron)</li>}
          </ul>
          <div className="botones">
            <a className="btn" href="#/fila">Ir a la fila de WhatsApp</a>
            <a className="btn sec" href={`#/prospectos?busqueda=${res.id}`}>Ver la lista</a>
          </div>
        </div>
      )}
    </section>
  )
}
