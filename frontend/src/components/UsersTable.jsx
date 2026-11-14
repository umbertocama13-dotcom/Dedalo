const ROLE_LABELS = { expert: "Esperto", operator: "Operatore" };

/**
 * Table of the users with their state and the expert actions. Users are never deleted:
 * a deactivated user cannot log in, but their searches and changes stay attributed.
 *
 * @param {{
 *   users: Array<{ id: number, username: string, role: string, is_active: boolean }>,
 *   currentUserId: number,
 *   onToggleActive: (user: object) => void,
 *   onResetPassword: (user: object) => void,
 * }} props
 */
export default function UsersTable({ users, currentUserId, onToggleActive, onResetPassword }) {
  if (users.length === 0) {
    return <p className="hint">Nessun utente.</p>;
  }

  return (
    <div className="table-wrapper">
      <table className="kb-table">
        <thead>
          <tr>
            <th>Username</th>
            <th>Ruolo</th>
            <th>Stato</th>
            <th>
              <span className="visually-hidden">Azioni</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {users.map((user) => (
            <tr key={user.id} className={user.is_active ? "" : "inactive-item"}>
              <td>{user.username}</td>
              <td>{ROLE_LABELS[user.role] ?? user.role}</td>
              <td>{user.is_active ? "Attivo" : <span className="badge inactive">disattivato</span>}</td>
              <td className="actions">
                <button type="button" className="secondary" onClick={() => onResetPassword(user)}>
                  Reimposta password
                </button>
                {/* An expert cannot deactivate their own account (the backend refuses it too). */}
                {user.id !== currentUserId && (
                  <button type="button" className={user.is_active ? "danger" : "secondary"} onClick={() => onToggleActive(user)}>
                    {user.is_active ? "Disattiva" : "Riattiva"}
                  </button>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
