/**
 * card-lister — "popular on TCGplayer" sheet writer.
 *
 * Deployed as a web app. popular.py POSTs {secret, cards:[...]} and this
 * appends only cards the sheet has never seen. A card that trends again
 * UPDATES its existing row, so there is exactly one row per card forever.
 *
 * The secret lives in Script Properties as SHEET_SECRET, never in this file.
 */

var HEADERS = ['Product ID', 'Name', 'Set', 'Rarity', 'Price',
               'Best Rank', 'Last Rank', 'Times Seen',
               'First Seen', 'Last Seen', 'URL'];

var COL = {id: 0, name: 1, set: 2, rarity: 3, price: 4, best: 5, last: 6,
           times: 7, first: 8, seen: 9, url: 10};

/**
 * Pure logic, so the tests can drive it with no Sheets service.
 * `rows` is the existing sheet body (no header). Mutated in place.
 * Returns {added: [card...], updated: n}.
 */
function applyCards(rows, cards, today) {
  var where = {};
  for (var i = 0; i < rows.length; i++) {
    where[String(rows[i][COL.id])] = i;
  }
  var added = [], updated = 0;
  for (var c = 0; c < cards.length; c++) {
    var card = cards[c];
    var id = String(card.product_id);
    if (!id || id === 'undefined') continue;      // never write a keyless row
    var at = where[id];
    if (at === undefined) {
      var row = [];
      row[COL.id] = id;
      row[COL.name] = card.name;
      row[COL.set] = card.set_name;
      row[COL.rarity] = card.rarity || '';
      row[COL.price] = card.price;
      row[COL.best] = card.rank;
      row[COL.last] = card.rank;
      row[COL.times] = 1;
      row[COL.first] = today;
      row[COL.seen] = today;
      row[COL.url] = card.url;
      where[id] = rows.length;
      rows.push(row);
      added.push(card);
    } else {
      var old = rows[at];
      old[COL.price] = card.price;
      old[COL.last] = card.rank;
      // Best Rank is the smallest number it has ever reached.
      old[COL.best] = Math.min(Number(old[COL.best]) || card.rank, card.rank);
      // Seen twice on the SAME day counts once - the run is daily.
      if (old[COL.seen] !== today) {
        old[COL.times] = (Number(old[COL.times]) || 0) + 1;
        old[COL.seen] = today;
      }
      updated++;
    }
  }
  return {added: added, updated: updated};
}

function today_() {
  return Utilities.formatDate(new Date(), 'America/Los_Angeles', 'yyyy-MM-dd');
}

function doPost(e) {
  try {
    var want = PropertiesService.getScriptProperties().getProperty('SHEET_SECRET');
    var body = JSON.parse(e.postData.contents);
    if (!want || body.secret !== want) {
      return json_({error: 'bad secret'});
    }
    var sheet = SpreadsheetApp.getActiveSpreadsheet().getSheets()[0];
    if (sheet.getLastRow() === 0) {
      sheet.appendRow(HEADERS);
      sheet.setFrozenRows(1);
    }
    var last = sheet.getLastRow();
    var rows = last > 1
      ? sheet.getRange(2, 1, last - 1, HEADERS.length).getValues()
      : [];
    var before = rows.length;
    var result = applyCards(rows, body.cards || [], today_());
    if (rows.length) {
      sheet.getRange(2, 1, rows.length, HEADERS.length).setValues(rows);
    }
    if (rows.length > before) {
      sheet.sort(COL.times + 1, false);
    }
    return json_(result);
  } catch (err) {
    return json_({error: String(err)});
  }
}

function json_(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj))
    .setMimeType(ContentService.MimeType.JSON);
}
