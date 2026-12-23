// The answer key. Every fault breaks one demo app on purpose, so its true cause is known.
// `switch`, `cause` and `why` never leave this file: the upload carries only what a real CI run has.
//
// product_bug   the app does the wrong thing
// test_bug      the app changed on purpose and the test still expects the old behaviour
// timing        the app does the right thing, later than the test waits
// environment   something around the app is broken: servers, accounts, data, network

/** Development set: look at these as often as you like while changing prompts and rules. */
const shop = [
  { id: 'shop-01', cause: 'test_bug', switch: 'basket-label', commit: 'Rename "Add to cart" to "Add to basket" (design request SHOP-214)', files: ['apps/shop/page.js'], why: 'The button has a new name. The tests look for the old one.' },
  { id: 'shop-02', cause: 'test_bug', switch: 'order-wording', commit: 'wip', files: ['apps/shop/page.js'], why: 'The confirmation has new wording. The order itself works.' },
  { id: 'shop-03', cause: 'test_bug', switch: 'mug-price', commit: 'Update Blue Mug to 275 from the January price list', files: ['apps/shop/products.js'], why: 'The price changed on purpose. The test expects the old total.' },
  { id: 'shop-04', cause: 'test_bug', switch: 'phone-required', commit: 'Ask for a phone number at checkout, the courier needs it', files: ['apps/shop/page.js', 'apps/shop/orders.js'], why: 'Checkout has a new required field that the test does not fill.' },
  { id: 'shop-05', cause: 'product_bug', switch: 'quantity-ignored', commit: 'Refactor cart totals', files: ['apps/shop/cart.js'], why: 'The total ignores the quantity.' },
  { id: 'shop-06', cause: 'product_bug', switch: 'catalogue-off-by-one', commit: 'Speed up the catalogue query', files: ['apps/shop/products.js'], why: 'The last product is dropped.' },
  { id: 'shop-07', cause: 'product_bug', switch: 'order-button-broken', commit: 'wip', files: ['apps/shop/page.js'], why: 'The click handler throws, so no order is sent.' },
  { id: 'shop-08', cause: 'product_bug', switch: 'order-crash', commit: 'Save the coupon with the order', files: ['apps/shop/orders.js'], why: 'The server reads a coupon that is not there and answers 500.' },
  { id: 'shop-09', cause: 'timing', switch: 'slow-catalogue', commit: 'wip', files: ['apps/shop/products.js'], why: 'The catalogue is correct but answers after 2.6 seconds.' },
  { id: 'shop-10', cause: 'timing', switch: 'slow-cart', commit: 'Batch cart writes', files: ['apps/shop/cart.js'], why: 'The cart is updated after 2.4 seconds.' },
  { id: 'shop-11', cause: 'timing', switch: 'slow-first-catalogue', commit: 'Update README', files: ['README.md'], why: 'One slow answer. The retry passes.' },
  { id: 'shop-12', cause: 'timing', switch: 'slow-order', commit: 'Send the invoice before confirming the order', files: ['apps/shop/orders.js'], why: 'The confirmation arrives after 3 seconds.' },
  { id: 'shop-13', cause: 'environment', server: false, commit: 'Fix a typo in the footer', files: ['apps/shop/page.js'], why: 'The server never started.' },
  { id: 'shop-14', cause: 'environment', switch: 'database-down', commit: 'wip', files: ['apps/shop/cart.js'], why: 'The database does not answer. Every call returns 503.' },
  { id: 'shop-15', cause: 'environment', switch: 'account-expired', commit: 'Add product images', files: ['apps/shop/page.js'], why: 'The password of the shared test account has expired.' },
  { id: 'shop-16', cause: 'environment', switch: 'payment-sandbox-down', commit: 'Refactor cart totals', files: ['apps/shop/cart.js'], why: 'The payment sandbox is down. The commit is a red herring.' },
]

/** Held-out test set: another app, written before any tuning. Run it only for the final table. */
const loans = [
  { id: 'loans-01', cause: 'test_bug', switch: 'queue-heading', commit: 'Rename the queue heading after the UX review', files: ['apps/loans/page.js'], why: 'The heading has a new name.' },
  { id: 'loans-02', cause: 'test_bug', switch: 'lakh-format', commit: 'wip', files: ['apps/loans/format.js'], why: 'The same amount is now written as "₹12 lakh".' },
  { id: 'loans-03', cause: 'test_bug', switch: 'reason-list', commit: 'Replace the free-text reason with a fixed list (audit finding)', files: ['apps/loans/page.js'], why: 'The text field became a list, so the test cannot type into it.' },
  { id: 'loans-04', cause: 'test_bug', switch: 'policy-multiple', commit: 'Apply the January lending policy: income multiple 40, was 48', files: ['apps/loans/policy.js'], why: 'The rule changed on purpose. The test expects the old amount.' },
  { id: 'loans-05', cause: 'test_bug', switch: 'confirm-dialog', commit: 'Ask for confirmation before approving', files: ['apps/loans/page.js'], why: 'Approving now needs a second click that the test does not make.' },
  { id: 'loans-06', cause: 'product_bug', switch: 'decision-swapped', commit: 'Simplify the decision handler', files: ['apps/loans/decisions.js'], why: 'Approving stores "Rejected".' },
  { id: 'loans-07', cause: 'product_bug', switch: 'emi-ignored', commit: 'wip', files: ['apps/loans/eligibility.js'], why: 'The amount ignores the existing EMI, against the formula shown beside it.' },
  { id: 'loans-08', cause: 'product_bug', switch: 'filter-ignored', commit: 'Add sorting to the queue', files: ['apps/loans/queue.js'], why: 'The filter returns every status.' },
  { id: 'loans-09', cause: 'product_bug', switch: 'score-missing', commit: 'Show the credit score in the details', files: ['apps/loans/page.js'], why: 'A missing score crashes the details panel.' },
  { id: 'loans-10', cause: 'product_bug', switch: 'reject-crash', commit: 'Store a reason code', files: ['apps/loans/decisions.js'], why: 'Rejecting fails with a database error in our own code.' },
  { id: 'loans-11', cause: 'timing', switch: 'slow-calculation', commit: 'wip', files: ['apps/loans/eligibility.js'], why: 'The calculation takes 4 seconds. The page still says "Calculating…".' },
  { id: 'loans-12', cause: 'timing', switch: 'slow-queue', commit: 'Add audit columns', files: ['apps/loans/queue.js'], why: 'The queue arrives after 2.7 seconds.' },
  { id: 'loans-13', cause: 'timing', switch: 'slow-first-decision', commit: 'Bump dependencies', files: ['package.json'], why: 'One slow answer. The retry passes.' },
  { id: 'loans-14', cause: 'timing', switch: 'approve-waits-for-score', commit: 'Disable Approve until the score is ready', files: ['apps/loans/page.js'], why: 'The button becomes clickable after 2.6 seconds.' },
  { id: 'loans-15', cause: 'timing', switch: 'loading-overlay', commit: 'Refresh scores when an application opens', files: ['apps/loans/page.js'], why: 'A loading layer covers the page for 2.6 seconds.' },
  { id: 'loans-16', cause: 'environment', switch: 'crash-midway', commit: 'Fix a typo', files: ['README.md'], why: 'The server dies in the middle of the run.' },
  { id: 'loans-17', cause: 'environment', switch: 'rates-service-down', commit: 'Refactor eligibility', files: ['apps/loans/eligibility.js'], why: 'Another team\'s service is unreachable. The commit is a red herring.' },
  { id: 'loans-18', cause: 'environment', switch: 'no-seed-data', commit: 'Move seeds to their own job', files: ['.github/workflows/e2e.yml'], why: 'The test database was never filled.' },
  { id: 'loans-19', cause: 'environment', baseURL: 'http://loans.staging.invalid', commit: 'wip', files: ['apps/loans/page.js'], why: 'The base URL points to a host that does not exist.' },
  { id: 'loans-20', cause: 'environment', switch: 'identity-rate-limit', commit: 'Add a tooltip to the amount', files: ['apps/loans/page.js'], why: 'The sign-in sandbox refuses the test tenant.' },
]

export const faults = [...shop.map((fault) => ({ app: 'shop', ...fault })), ...loans.map((fault) => ({ app: 'loans', ...fault }))]

/** Healthy runs come first, so every test has a history. Two of them contain a flaky test. */
export const history = {
  shop: ['Add the Notebook', 'Show prices in rupees', 'Tidy styles', { commit: 'Update dependencies', switch: 'slow-first-catalogue' }, 'Label the search box', 'Add a cart total', { commit: 'Move CI to new runners', switch: 'slow-first-catalogue' }, 'Fix a spelling mistake'],
  loans: ['Add the queue', 'Show the EMI', { commit: 'Move CI to new runners', switch: 'slow-first-decision' }, 'Add a status filter', 'Require a reason for rejections', 'Tidy styles', { commit: 'Update dependencies', switch: 'slow-first-decision' }, 'Fix a spelling mistake'],
}
