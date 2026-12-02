// Loads the REAL Code.gs through vm, so the logic is never duplicated here.
const {test} = require('node:test');
const assert = require('node:assert');
const fs = require('fs');
const vm = require('vm');
const path = require('path');

const ctx = {Math, Number, String, JSON, Date};
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(path.join(__dirname, 'Code.gs'), 'utf8'), ctx);

const card = (id, rank, price) => ({
  product_id: id, name: 'Card ' + id, set_name: 'Some Set', rarity: 'Rare',
  price: price, rank: rank, url: 'https://www.tcgplayer.com/product/' + id,
});

test('P12e: a card the sheet has never seen is appended once', () => {
  const rows = [];
  const r = ctx.applyCards(rows, [card('111', 1, 10)], '2026-09-15');
  assert.strictEqual(rows.length, 1);
  assert.strictEqual(r.added.length, 1);
  assert.deepStrictEqual([...rows[0].slice(0, 3)], ['111', 'Card 111', 'Some Set']);
  assert.strictEqual(rows[0][7], 1);          // Times Seen
});

test('P12f: the SAME card tomorrow updates its row, it never repeats', () => {
  const rows = [];
  ctx.applyCards(rows, [card('111', 9, 10)], '2026-09-15');
  const r = ctx.applyCards(rows, [card('111', 3, 12.5)], '2026-09-16');
  assert.strictEqual(rows.length, 1, 'duplicate row written');
  assert.strictEqual(r.added.length, 0, 'announced an old card as new');
  assert.strictEqual(r.updated, 1);
  assert.strictEqual(rows[0][4], 12.5);       // Price refreshed
  assert.strictEqual(rows[0][5], 3);          // Best Rank improved 9 -> 3
  assert.strictEqual(rows[0][6], 3);          // Last Rank
  assert.strictEqual(rows[0][7], 2);          // Times Seen
  assert.strictEqual(rows[0][8], '2026-09-15'); // First Seen unchanged
  assert.strictEqual(rows[0][9], '2026-09-16');
});

test('P12g: a worse rank later does not spoil Best Rank', () => {
  const rows = [];
  ctx.applyCards(rows, [card('111', 2, 10)], '2026-09-15');
  ctx.applyCards(rows, [card('111', 20, 10)], '2026-09-16');
  assert.strictEqual(rows[0][5], 2);
  assert.strictEqual(rows[0][6], 20);
});

test('P12h: twice in one day counts as one sighting', () => {
  const rows = [];
  ctx.applyCards(rows, [card('111', 2, 10)], '2026-09-15');
  ctx.applyCards(rows, [card('111', 4, 10)], '2026-09-15');
  assert.strictEqual(rows[0][7], 1);
});

test('P12i: two cards in one push land on two rows, keyed by product id', () => {
  const rows = [];
  const r = ctx.applyCards(rows, [card('111', 1, 10), card('222', 2, 20)], '2026-09-15');
  assert.strictEqual(rows.length, 2);
  assert.strictEqual(r.added.length, 2);
});

test('P12j: a card with no product id is refused, not written blank', () => {
  const rows = [];
  const bad = card('111', 1, 10);
  delete bad.product_id;
  const r = ctx.applyCards(rows, [bad], '2026-09-15');
  assert.strictEqual(rows.length, 0);
  assert.strictEqual(r.added.length, 0);
});
