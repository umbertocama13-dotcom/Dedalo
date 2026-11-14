/**
 * Banner shown once after a successful login preceded by several failed attempts for the
 * same username: the rightful user learns that someone tried their account.
 *
 * @param {{ attempts: number, onClose: () => void }} props
 */
export default function LoginWarning({ attempts, onClose }) {
  return (
    <div className="login-warning" role="alert">
      <span>
        Attenzione: prima di questo accesso sono stati effettuati <strong>{attempts}</strong> tentativi di accesso non
        riusciti con il tuo username. Se non eri tu, avvisa un esperto e cambia la password.
      </span>
      <button type="button" className="secondary" onClick={onClose}>
        Ho capito
      </button>
    </div>
  );
}
