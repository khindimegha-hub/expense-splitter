// Local development talks to a local backend; the deployed site talks to Render.
const IS_LOCAL = ['localhost', '127.0.0.1', ''].includes(window.location.hostname);
const API_BASE = IS_LOCAL
  ? 'http://127.0.0.1:5000/api'
  : 'https://expense-splitter-api-sr80.onrender.com/api';

const TOKEN_KEY = 'expense_splitter_token';

let currentGroupId = null;
let currentUser = null;
let authMode = 'login'; // 'login' | 'register'

// ---------- DOM references ----------
const authView = document.getElementById('auth-view');
const groupsView = document.getElementById('groups-view');
const groupDetailView = document.getElementById('group-detail-view');
const groupsList = document.getElementById('groups-list');
const groupDetailTitle = document.getElementById('group-detail-title');
const deleteGroupBtn = document.getElementById('delete-group-btn');
const membersList = document.getElementById('members-list');
const expensesList = document.getElementById('expenses-list');
const balancesList = document.getElementById('balances-list');
const settlementsList = document.getElementById('settlements-list');
const settlementsSubtitle = document.getElementById('settlements-subtitle');
const paidBySelect = document.getElementById('expense-paid-by-select');
const splitCheckboxes = document.getElementById('expense-split-checkboxes');
const toast = document.getElementById('toast');
const userBar = document.getElementById('user-bar');
const userNameLabel = document.getElementById('user-name');
const addMemberForm = document.getElementById('add-member-form');
const memberEmailHint = document.getElementById('member-email-hint');

// ---------- Token storage (localStorage can be blocked, so always guard it) ----------

function getToken() {
  try { return localStorage.getItem(TOKEN_KEY); } catch (e) { return null; }
}

function setToken(token) {
  try { localStorage.setItem(TOKEN_KEY, token); } catch (e) { /* private mode: stay logged in for this page only */ }
}

function clearToken() {
  try { localStorage.removeItem(TOKEN_KEY); } catch (e) { /* ignore */ }
}

// ---------- Utility ----------

let toastTimer = null;
function showToast(message, isError = false) {
  toast.textContent = message;
  toast.classList.remove('hidden');
  toast.classList.toggle('error', isError);
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => toast.classList.add('hidden'), 3000);
}

/**
 * Calls the API. Sends the login token automatically.
 * If the server says 401 on a normal call, the session is over: go back to login.
 * Pass { auth: false } for the login/register calls themselves.
 */
async function apiCall(endpoint, method = 'GET', body = null, { auth = true } = {}) {
  const headers = { 'Content-Type': 'application/json' };
  const token = getToken();
  if (auth && token) headers.Authorization = `Bearer ${token}`;

  const options = { method, headers };
  if (body) options.body = JSON.stringify(body);

  let response;
  let data = {};
  try {
    response = await fetch(`${API_BASE}${endpoint}`, options);
    data = await response.json().catch(() => ({})); // e.g. an HTML 502 while Render wakes up
  } catch (err) {
    showToast('Cannot reach the server. If it was idle, wait a minute and retry.', true);
    throw err;
  }

  if (auth && response.status === 401) {
    logout('Your session expired. Please log in again.');
    throw new Error('unauthorized');
  }

  if (!response.ok) {
    const message = data.error || 'Something went wrong';
    showToast(message, true);
    throw new Error(message);
  }
  return data;
}

function initials(name) {
  return name.trim().charAt(0).toUpperCase();
}

function escapeHtml(str) {
  const div = document.createElement('div');
  div.textContent = str;
  return div.innerHTML;
}

// ---------- View switching ----------

function showOnly(view) {
  [authView, groupsView, groupDetailView].forEach(v => v.classList.add('hidden'));
  view.classList.remove('hidden');
}

function showAuthView() {
  currentGroupId = null;
  userBar.classList.add('hidden');
  setAuthMode('login'); // always come back to the login form, never a stale "register" form
  showOnly(authView);
}

function showGroupsView() {
  currentGroupId = null;
  showOnly(groupsView);
  loadGroups();
}

function showGroupDetailView(groupId) {
  currentGroupId = groupId;
  showOnly(groupDetailView);
  loadGroupDetail(groupId);
}

// ---------- Auth ----------

function setAuthMode(mode) {
  authMode = mode;
  const registering = mode === 'register';
  document.getElementById('auth-title').textContent = registering ? 'Create account' : 'Log in';
  document.getElementById('auth-submit-btn').textContent = registering ? 'Create account' : 'Log in';
  document.getElementById('auth-switch-text').textContent = registering ? 'Already have an account?' : 'New here?';
  document.getElementById('auth-switch-btn').textContent = registering ? 'Log in' : 'Create an account';
  document.getElementById('auth-name-input').classList.toggle('hidden', !registering);
  document.getElementById('auth-name-input').required = registering;
  document.getElementById('auth-password-input').autocomplete = registering ? 'new-password' : 'current-password';
}

function enterApp(user) {
  currentUser = user;
  userNameLabel.textContent = `Signed in as ${user.name}`;
  userBar.classList.remove('hidden');
  showGroupsView();
}

function logout(message) {
  clearToken();
  currentUser = null;
  showAuthView();
  if (message) showToast(message, true);
}

document.getElementById('auth-switch-btn').addEventListener('click', () => {
  setAuthMode(authMode === 'login' ? 'register' : 'login');
});

document.getElementById('auth-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  const email = document.getElementById('auth-email-input').value.trim();
  const password = document.getElementById('auth-password-input').value;
  const payload = { email, password };
  if (authMode === 'register') {
    payload.name = document.getElementById('auth-name-input').value.trim();
  }

  try {
    const result = await apiCall(`/auth/${authMode}`, 'POST', payload, { auth: false });
    setToken(result.token);
    document.getElementById('auth-password-input').value = '';
    enterApp(result.user);
  } catch (err) {
    // error already shown via toast in apiCall
  }
});

document.getElementById('logout-btn').addEventListener('click', () => logout());

// ---------- Groups ----------

async function loadGroups() {
  groupsList.innerHTML = '<p class="muted-text">Loading...</p>';
  try {
    const groups = await apiCall('/groups');

    if (groups.length === 0) {
      groupsList.innerHTML = '<p class="empty-state">No groups yet. Create one to get started.</p>';
      return;
    }

    groupsList.innerHTML = '';
    groups.forEach(group => {
      const card = document.createElement('div');
      card.className = 'group-card';
      // Only the owner may delete a group, so only the owner sees the delete button.
      const deleteButton = group.is_owner
        ? `<button class="group-delete-btn" data-group-id="${group.id}" title="Delete group">✕</button>`
        : '';
      card.innerHTML = `
        <div class="group-card-top">
          <h4>${escapeHtml(group.name)}</h4>
          ${deleteButton}
        </div>
        <p class="member-count">${group.member_count} member${group.member_count !== 1 ? 's' : ''}</p>
      `;
      card.addEventListener('click', () => showGroupDetailView(group.id));
      groupsList.appendChild(card);
    });

    // Attach delete handlers — stopPropagation prevents the card's click
    // (which opens the group) from firing when the delete button is clicked
    document.querySelectorAll('.group-delete-btn').forEach(btn => {
      btn.addEventListener('click', async (e) => {
        e.stopPropagation();
        const groupId = btn.getAttribute('data-group-id');

        if (!confirm('Delete this group and all its expenses? This cannot be undone.')) return;

        try {
          await apiCall(`/groups/${groupId}`, 'DELETE');
          showToast('Group deleted');
          loadGroups();
        } catch (err) {
          // error shown via toast
        }
      });
    });
  } catch (err) {
    groupsList.innerHTML = '<p class="empty-state">Failed to load groups.</p>';
  }
}

document.getElementById('show-create-group-btn').addEventListener('click', () => {
  document.getElementById('create-group-form').classList.remove('hidden');
});

document.getElementById('cancel-create-group-btn').addEventListener('click', () => {
  document.getElementById('create-group-form').classList.add('hidden');
  document.getElementById('group-name-input').value = '';
});

document.getElementById('create-group-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  const nameInput = document.getElementById('group-name-input');
  const name = nameInput.value.trim();
  if (!name) return;

  try {
    await apiCall('/groups', 'POST', { name });
    nameInput.value = '';
    document.getElementById('create-group-form').classList.add('hidden');
    showToast('Group created');
    loadGroups();
  } catch (err) {
    // error already shown via toast in apiCall
  }
});

document.getElementById('back-to-groups-btn').addEventListener('click', showGroupsView);

// ---------- Group Detail ----------

async function loadGroupDetail(groupId) {
  try {
    const group = await apiCall(`/groups/${groupId}`);
    groupDetailTitle.textContent = group.name;
    deleteGroupBtn.classList.toggle('hidden', !group.is_owner);
    renderMembers(group.members);
    populateExpenseFormOptions(group.members);

    await Promise.all([
      loadExpenses(groupId),
      loadBalancesAndSettlements(groupId)
    ]);
  } catch (err) {
    if (getToken()) showGroupsView();
  }
}

function renderMembers(members) {
  if (members.length === 0) {
    membersList.innerHTML = '<li class="muted-text">No members yet. Add someone to get started.</li>';
    return;
  }

  membersList.innerHTML = '';
  members.forEach(member => {
    const li = document.createElement('li');
    const linkedBadge = member.user_id ? ' <span class="muted-text" title="Has an account">✓</span>' : '';
    li.innerHTML = `
      <span class="member-avatar">
        <span class="avatar-circle">${initials(member.name)}</span>
        ${escapeHtml(member.name)}${linkedBadge}
      </span>
      <button class="member-delete-btn" data-member-id="${member.id}" title="Remove member">✕</button>
    `;
    membersList.appendChild(li);
  });

  // Attach delete handlers
  document.querySelectorAll('.member-delete-btn').forEach(btn => {
    btn.addEventListener('click', async () => {
      const memberId = btn.getAttribute('data-member-id');
      if (!confirm('Remove this member?')) return;

      try {
        await apiCall(`/members/${memberId}`, 'DELETE');
        showToast('Member removed');
        loadGroupDetail(currentGroupId);
      } catch (err) {
        // error shown via toast — will show the backend's message if the
        // member has existing expenses (deletion is blocked in that case)
      }
    });
  });
}

document.getElementById('show-add-member-btn').addEventListener('click', () => {
  addMemberForm.classList.remove('hidden');
  memberEmailHint.classList.remove('hidden');
  document.getElementById('member-name-input').focus();
});

addMemberForm.addEventListener('submit', async (e) => {
  e.preventDefault();
  const nameInput = document.getElementById('member-name-input');
  const emailInput = document.getElementById('member-email-input');
  const name = nameInput.value.trim();
  const email = emailInput.value.trim();
  if (!name || !currentGroupId) return;

  const payload = { name };
  if (email) payload.email = email;

  try {
    await apiCall(`/groups/${currentGroupId}/members`, 'POST', payload);
    nameInput.value = '';
    emailInput.value = '';
    showToast('Member added');
    loadGroupDetail(currentGroupId);
  } catch (err) {
    // error already shown via toast
  }
});

// ---------- Delete Group (from detail view) ----------

deleteGroupBtn.addEventListener('click', async () => {
  if (!currentGroupId) return;
  if (!confirm('Delete this group and all its expenses? This cannot be undone.')) return;

  try {
    await apiCall(`/groups/${currentGroupId}`, 'DELETE');
    showToast('Group deleted');
    showGroupsView();
  } catch (err) {
    // error shown via toast
  }
});

// ---------- Expenses ----------

function populateExpenseFormOptions(members) {
  // Payer dropdown
  paidBySelect.innerHTML = '';
  members.forEach(member => {
    const option = document.createElement('option');
    option.value = member.id;
    option.textContent = member.name;
    paidBySelect.appendChild(option);
  });

  // Split checkboxes — all checked by default (equal split among everyone)
  splitCheckboxes.innerHTML = '';
  members.forEach(member => {
    const label = document.createElement('label');
    label.className = 'checkbox-item';
    label.innerHTML = `
      <input type="checkbox" value="${member.id}" checked>
      ${escapeHtml(member.name)}
    `;
    splitCheckboxes.appendChild(label);
  });
}

async function loadExpenses(groupId) {
  try {
    const expenses = await apiCall(`/groups/${groupId}/expenses`);
    renderExpenses(expenses);
  } catch (err) {
    expensesList.innerHTML = '<li class="muted-text">Failed to load expenses.</li>';
  }
}

function renderExpenses(expenses) {
  if (expenses.length === 0) {
    expensesList.innerHTML = '<li class="muted-text">No expenses yet.</li>';
    return;
  }

  expensesList.innerHTML = '';
  expenses.forEach(expense => {
    const li = document.createElement('li');
    const splitNames = expense.splits.map(s => s.member_name).join(', ');
    li.innerHTML = `
      <div class="expense-item-row">
        <div class="expense-item">
          <div class="expense-item-top">
            <span>${escapeHtml(expense.description)}</span>
            <span class="expense-amount">₹${expense.amount.toFixed(2)}</span>
          </div>
          <span class="expense-item-meta">Paid by ${escapeHtml(expense.paid_by)} · split between ${escapeHtml(splitNames)}</span>
        </div>
        <button class="expense-delete-btn" data-expense-id="${expense.id}" title="Delete expense">✕</button>
      </div>
    `;
    expensesList.appendChild(li);
  });

  // Attach delete handlers
  document.querySelectorAll('.expense-delete-btn').forEach(btn => {
    btn.addEventListener('click', async () => {
      const expenseId = btn.getAttribute('data-expense-id');
      if (!confirm('Delete this expense?')) return;

      try {
        await apiCall(`/expenses/${expenseId}`, 'DELETE');
        showToast('Expense deleted');
        await Promise.all([
          loadExpenses(currentGroupId),
          loadBalancesAndSettlements(currentGroupId)
        ]);
      } catch (err) {
        // error shown via toast
      }
    });
  });
}

document.getElementById('show-add-expense-btn').addEventListener('click', () => {
  document.getElementById('add-expense-form').classList.remove('hidden');
});

document.getElementById('cancel-add-expense-btn').addEventListener('click', () => {
  document.getElementById('add-expense-form').classList.add('hidden');
  resetExpenseForm();
});

function resetExpenseForm() {
  document.getElementById('expense-desc-input').value = '';
  document.getElementById('expense-amount-input').value = '';
}

document.getElementById('add-expense-form').addEventListener('submit', async (e) => {
  e.preventDefault();

  const description = document.getElementById('expense-desc-input').value.trim();
  const amount = parseFloat(document.getElementById('expense-amount-input').value);
  const paidById = parseInt(paidBySelect.value, 10);

  const checkedBoxes = splitCheckboxes.querySelectorAll('input[type="checkbox"]:checked');
  const splitBetween = Array.from(checkedBoxes).map(cb => parseInt(cb.value, 10));

  if (!description || !amount || amount <= 0) {
    showToast('Please enter a description and valid amount', true);
    return;
  }

  if (splitBetween.length === 0) {
    showToast('Select at least one person to split with', true);
    return;
  }

  try {
    await apiCall(`/groups/${currentGroupId}/expenses`, 'POST', {
      description,
      amount,
      paid_by_id: paidById,
      split_between: splitBetween
    });

    resetExpenseForm();
    document.getElementById('add-expense-form').classList.add('hidden');
    showToast('Expense added');

    await Promise.all([
      loadExpenses(currentGroupId),
      loadBalancesAndSettlements(currentGroupId)
    ]);
  } catch (err) {
    // error already shown via toast
  }
});

// ---------- Balances + Settlements ----------

async function loadBalancesAndSettlements(groupId) {
  try {
    const data = await apiCall(`/groups/${groupId}/settlements`);
    renderBalances(data.balances);
    renderSettlements(data.settlements);
  } catch (err) {
    balancesList.innerHTML = '<li class="muted-text">Failed to load balances.</li>';
    settlementsList.innerHTML = '<li class="muted-text">Failed to load settlements.</li>';
  }
}

function renderBalances(balances) {
  if (balances.length === 0) {
    balancesList.innerHTML = '<li class="muted-text">No members yet.</li>';
    return;
  }

  balancesList.innerHTML = '';
  balances.forEach(entry => {
    const li = document.createElement('li');
    let statusClass = 'balance-zero';
    let statusText = 'settled up';

    // balance_paise is an exact integer, so "settled" means exactly 0 (no 0.01 fudge).
    if (entry.balance_paise > 0) {
      statusClass = 'balance-positive';
      statusText = `is owed ₹${entry.balance.toFixed(2)}`;
    } else if (entry.balance_paise < 0) {
      statusClass = 'balance-negative';
      statusText = `owes ₹${Math.abs(entry.balance).toFixed(2)}`;
    }

    li.innerHTML = `
      <span>${escapeHtml(entry.member_name)}</span>
      <span class="${statusClass}">${statusText}</span>
    `;
    balancesList.appendChild(li);
  });
}

function renderSettlements(settlements) {
  if (settlements.length === 0) {
    settlementsSubtitle.textContent = 'Everyone is settled up! 🎉';
    settlementsList.innerHTML = '';
    return;
  }

  settlementsSubtitle.textContent = `${settlements.length} transaction${settlements.length !== 1 ? 's' : ''} to settle everyone up:`;
  settlementsList.innerHTML = '';
  settlements.forEach(txn => {
    const li = document.createElement('li');
    li.innerHTML = `
      <span class="settlement-item">
        <strong>${escapeHtml(txn.from)}</strong>
        <span class="settlement-arrow">→</span>
        <strong>${escapeHtml(txn.to)}</strong>
      </span>
      <span class="settlement-amount">₹${txn.amount.toFixed(2)}</span>
    `;
    settlementsList.appendChild(li);
  });
}

// ---------- Init ----------

async function init() {
  setAuthMode('login');
  if (!getToken()) {
    showAuthView();
    return;
  }
  try {
    const user = await apiCall('/auth/me');
    enterApp(user);
  } catch (err) {
    // a 401 already sent us back to the login screen; for network errors, show it too
    if (authView.classList.contains('hidden')) showAuthView();
  }
}

init();
