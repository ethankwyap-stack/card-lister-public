/**
 * card-lister order bot — Google Apps Script.
 *
 * Every 5 minutes it searches Gmail for new TCGplayer order emails, sends one
 * Telegram message per order, then labels the thread so it can never send twice.
 *
 * Runs on Google's servers, so it works with the Mac lid shut.
 *
 * Setup: Extensions > Apps Script, paste this in, then
 *   Project Settings > Script Properties:
 *     TELEGRAM_TOKEN   the bot token
 *     TELEGRAM_CHAT_ID the chat id
 *   Triggers > Add Trigger > checkOrders > Time-driven > Minutes > Every 5 minutes
 */

var LABEL = "card-order-notified";

// Search both marketplaces and exclude member messages.
var QUERY = '{from:tcgplayer.com from:ebay.com} -from:members.ebay.com' +
            ' newer_than:2d -label:' + LABEL;

// Words that mean "somebody bought something", as opposed to marketing mail.
var ORDER_WORDS = /(new order|order confirmation|order number|you sold|you made the sale|order total|order shipped|purchase)/i;

// Checked FIRST. These all sit next to a real sale and read like one.
// "Congrats on your recent sale" appears in eBay's payout-setup nag, which is
// not an order and must never wake him up.
var NOISE_WORDS = /(has been relisted|selling tips|sent your payout|total payout|action needed|shipping label|sent a message about|newsletter|unsubscribe from marketing)/i;


function isOrder(message) {
  var text = message.getSubject() + "\n" + message.getPlainBody();
  if (NOISE_WORDS.test(text)) return false;
  return ORDER_WORDS.test(text);
}


function findOrderNumber(text) {
  var m = text.match(/order\s*(?:number|#|id)\s*[:#]?\s*([A-Z0-9-]{4,})/i);
  return m ? m[1] : null;
}


function findTotal(text) {
  // "$12.45", "$ 12.45" and "USD 12.45" all mean the same thing.
  var m = text.match(/(?:order\s*)?total\s*[:]?\s*(?:\$|USD)\s*([0-9]+(?:\.[0-9]{2})?)/i);
  if (!m) m = text.match(/\$\s*([0-9]+\.[0-9]{2})/);
  return m ? parseFloat(m[1]).toFixed(2) : null;
}


function summarise(message) {
  var subject = message.getSubject();
  var text = subject + "\n" + message.getPlainBody();
  var number = findOrderNumber(text);
  var total = findTotal(text);

  var lines = ["A card sold."];
  if (number) lines.push("Order " + number);
  if (total) lines.push("Total $" + total);
  // Always carry the subject: a parse miss must still tell him something real.
  lines.push(subject);
  return lines.join("\n");
}


function telegram(text) {
  var props = PropertiesService.getScriptProperties();
  var token = props.getProperty("TELEGRAM_TOKEN");
  var chatId = props.getProperty("TELEGRAM_CHAT_ID");
  if (!token || !chatId) throw new Error("Set TELEGRAM_TOKEN and TELEGRAM_CHAT_ID first.");

  UrlFetchApp.fetch("https://api.telegram.org/bot" + token + "/sendMessage", {
    method: "post",
    payload: { chat_id: chatId, text: text },
    muteHttpExceptions: true
  });
}


function label() {
  return GmailApp.getUserLabelByName(LABEL) || GmailApp.createLabel(LABEL);
}


function checkOrders() {
  var tag = label();
  var threads = GmailApp.search(QUERY, 0, 20);
  for (var i = 0; i < threads.length; i++) {
    var messages = threads[i].getMessages();
    var sent = false;
    for (var j = 0; j < messages.length; j++) {
      if (!isOrder(messages[j])) continue;
      telegram(summarise(messages[j]));
      sent = true;
    }
    // Label the thread either way. An email that is not an order will never
    // become one, and re-reading it every 5 minutes forever is waste.
    threads[i].addLabel(tag);
    if (sent) Logger.log("notified: " + threads[i].getFirstMessageSubject());
  }
  Logger.log("checked " + threads.length + " threads");
}


/** Run this once by hand to prove the Telegram half works. */
function testPing() {
  telegram("Order bot is alive. This is a test.");
}
