// P11 — the order bot's parsing and de-duplication. Runs with `node --test`.
// It loads the REAL Code.gs so there is only ever one copy of the logic.
const test = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const src = fs.readFileSync(path.join(__dirname, "Code.gs"), "utf8");
const bot = {};
vm.createContext(bot);
vm.runInContext(src, bot);

const mail = (subject, body) => ({
  getSubject: () => subject,
  getPlainBody: () => body,
});

test("P11: a synthetic order email becomes a message naming the order and total", () => {
  const text = bot.summarise(mail(
    "TCGplayer: You have a new order!",
    "Order Number: 1A2B3C4D\nOrder Total: $12.45\nShip by: Sep 10"));
  assert.match(text, /1A2B3C4D/);
  assert.match(text, /\$12\.45/);
});

test("P11a: a missing order number still sends something useful", () => {
  const text = bot.summarise(mail("TCGplayer order shipped", "no numbers here"));
  assert.match(text, /TCGplayer order shipped/);
  assert.ok(text.length > 0);
});

test("P11b: the search query skips threads already labelled", () => {
  assert.match(bot.QUERY, /-label:/);
  assert.match(bot.QUERY, /tcgplayer/i);
  assert.match(bot.QUERY, /newer_than:/);
});

test("P11c: a dollar total is read even when it is written oddly", () => {
  assert.match(bot.summarise(mail("x", "ORDER TOTAL:  $ 8.04")), /\$8\.04/);
  assert.match(bot.summarise(mail("x", "Total: USD 3.00")), /\$3\.00/);
});

test("P11d: a non-order email from tcgplayer is ignored", () => {
  assert.strictEqual(bot.isOrder(mail(
    "Weekly TCGplayer newsletter", "Deals on sleeves this week")), false);
  assert.strictEqual(bot.isOrder(mail(
    "TCGplayer: You have a new order!", "Order Number: 9Z")), true);
});

// Synthetic mailbox examples; no personal correspondence.
test("P11e: a synthetic eBay sale email counts as an order", () => {
  assert.strictEqual(bot.isOrder(mail(
    "You made the sale for Example Trading Card",
    "Next, pack it up and ship it out.")), true);
});

test("P11f: eBay's noisy mail is NOT an order", () => {
  const noise = [
    ["\u{1F3F7} Example Card... has been relisted", "Check our selling tips"],
    ["We sent your payout", "Total payout $40.32 Sent to Example Bank"],
    ["Action needed: Update account details to get paid", "Congrats on your recent sale!"],
    ["eBay shipping label for Example Trading Card", "Ship your item by 02-04-2026"],
    ["example-buyer sent a message about Example Card #123456789000",
     "New message: I can buy it right now for $50"],
  ];
  for (const [subject, body] of noise) {
    assert.strictEqual(bot.isOrder(mail(subject, body)), false,
      `should be ignored: ${subject}`);
  }
});

test("P11g: the query covers eBay as well as TCGplayer, and drops member mail", () => {
  assert.match(bot.QUERY, /ebay\.com/);
  assert.match(bot.QUERY, /-from:.*members\.ebay\.com/);
});
