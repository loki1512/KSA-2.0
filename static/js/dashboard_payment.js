'use strict';

let selectedPaymentCustomer = null;
let paymentSearchTimer = null;
let paymentSearchToken = 0;

document.addEventListener('DOMContentLoaded', () => {
  const searchInput = document.getElementById('paymentCustomerSearch');
  const form = document.getElementById('recordPaymentForm');
  const modal = document.getElementById('recordPaymentModal');

  searchInput.addEventListener('input', () => {
    selectedPaymentCustomer = null;
    paymentSearchToken += 1;
    clearTimeout(paymentSearchTimer);
    const query = searchInput.value.trim();
    if (!query) {
      hidePaymentCustomerSuggestions();
      return;
    }
    paymentSearchTimer = setTimeout(() => searchPaymentCustomers(query), 250);
  });

  document.getElementById('clearPaymentCustomer').addEventListener('click', clearPaymentCustomer);
  form.addEventListener('submit', submitDashboardPayment);
  modal.addEventListener('click', event => {
    if (event.target === modal) closeRecordPaymentModal();
  });
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && !modal.hidden) closeRecordPaymentModal();
  });
});

function openRecordPaymentModal() {
  const modal = document.getElementById('recordPaymentModal');
  document.getElementById('recordPaymentForm').reset();
  document.getElementById('paymentDate').value = localPaymentDate();
  document.getElementById('recordPaymentStatus').textContent = '';
  selectedPaymentCustomer = null;
  showPaymentCustomerSearch();
  modal.hidden = false;
  document.getElementById('paymentCustomerSearch').focus();
}

function closeRecordPaymentModal() {
  document.getElementById('recordPaymentModal').hidden = true;
  hidePaymentCustomerSuggestions();
  clearTimeout(paymentSearchTimer);
  paymentSearchToken += 1;
}

async function searchPaymentCustomers(query) {
  const token = ++paymentSearchToken;
  const suggestions = document.getElementById('paymentCustomerSuggestions');
  try {
    const response = await fetch(`/api/customers/search?q=${encodeURIComponent(query)}`);
    const customers = await response.json();
    if (!response.ok) throw new Error(customers.error || 'Customer search failed');
    if (token !== paymentSearchToken) return;
    renderPaymentCustomerSuggestions(customers);
  } catch (error) {
    if (token !== paymentSearchToken) return;
    suggestions.textContent = 'Could not search customers. Try again.';
    suggestions.hidden = false;
  }
}

function renderPaymentCustomerSuggestions(customers) {
  const suggestions = document.getElementById('paymentCustomerSuggestions');
  suggestions.replaceChildren();

  if (!customers.length) {
    suggestions.textContent = 'No customers found.';
    suggestions.hidden = false;
    return;
  }

  customers.forEach(customer => {
    const option = document.createElement('button');
    option.type = 'button';
    option.className = 'dashboard-customer-option';

    const name = document.createElement('span');
    name.textContent = customer.name;
    option.appendChild(name);

    if (customer.phone) {
      const phone = document.createElement('small');
      phone.textContent = customer.phone;
      option.appendChild(phone);
    }

    option.addEventListener('click', () => selectPaymentCustomer(customer));
    suggestions.appendChild(option);
  });
  suggestions.hidden = false;
}

function selectPaymentCustomer(customer) {
  paymentSearchToken += 1;
  selectedPaymentCustomer = customer;
  document.getElementById('paymentCustomerSelectedName').textContent =
    customer.phone ? `${customer.name} · ${customer.phone}` : customer.name;
  document.getElementById('paymentCustomerSelected').hidden = false;
  document.getElementById('paymentCustomerSearchWrap').hidden = true;
  hidePaymentCustomerSuggestions();
  document.getElementById('paymentAmount').focus();
}

function clearPaymentCustomer() {
  selectedPaymentCustomer = null;
  showPaymentCustomerSearch();
  document.getElementById('paymentCustomerSearch').value = '';
  document.getElementById('paymentCustomerSelected').hidden = true;
  document.getElementById('paymentCustomerSearch').focus();
}

function showPaymentCustomerSearch() {
  document.getElementById('paymentCustomerSearchWrap').hidden = false;
  document.getElementById('paymentCustomerSelected').hidden = true;
}

function hidePaymentCustomerSuggestions() {
  const suggestions = document.getElementById('paymentCustomerSuggestions');
  suggestions.hidden = true;
  suggestions.replaceChildren();
}

async function submitDashboardPayment(event) {
  event.preventDefault();
  const status = document.getElementById('recordPaymentStatus');
  const amount = Number(document.getElementById('paymentAmount').value);
  const paymentDate = document.getElementById('paymentDate').value;

  status.textContent = '';
  if (!selectedPaymentCustomer) {
    status.textContent = 'Select a customer first.';
    document.getElementById('paymentCustomerSearch').focus();
    return;
  }
  if (!Number.isFinite(amount) || amount <= 0) {
    status.textContent = 'Enter an amount greater than zero.';
    document.getElementById('paymentAmount').focus();
    return;
  }
  if (!paymentDate) {
    status.textContent = 'Choose a payment date.';
    document.getElementById('paymentDate').focus();
    return;
  }

  const button = document.getElementById('submitRecordPayment');
  button.disabled = true;
  button.textContent = 'Saving...';
  try {
    const response = await fetch('/api/payments', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        customer_id: selectedPaymentCustomer.id,
        amount,
        method: document.getElementById('paymentMethod').value,
        payment_datetime: `${paymentDate}T12:00:00`,
        notes: document.getElementById('paymentNotes').value.trim() || null
      })
    });
    const result = await response.json();
    if (!response.ok) {
      status.textContent = result.message || result.error || 'Could not record payment.';
      return;
    }

    closeRecordPaymentModal();
    window.location.reload();
  } catch (error) {
    console.error('Payment recording failed', error);
    status.textContent = 'Could not record payment. Try again.';
  } finally {
    button.disabled = false;
    button.textContent = 'Record Payment';
  }
}

function localPaymentDate() {
  const now = new Date();
  const month = String(now.getMonth() + 1).padStart(2, '0');
  const day = String(now.getDate()).padStart(2, '0');
  return `${now.getFullYear()}-${month}-${day}`;
}
