// Schedule calendar: clicking a day opens a pop-up with that day's events
// (copied from the page's <template id="cal-day-YYYY-MM-DD">). Days with no
// events, and browsers without <dialog>, fall back to the link, which shows
// the day's list under the calendar.
(function () {
  document.querySelectorAll("[data-calendar]").forEach(function (cal) {
    var dialog = cal.querySelector(".cal__dialog");
    if (!dialog || typeof dialog.showModal !== "function") return;
    var body = dialog.querySelector(".cal__dialog-body");

    cal.addEventListener("click", function (e) {
      var day = e.target.closest("[data-day]");
      if (!day) return;
      var tpl = document.getElementById("cal-day-" + day.dataset.day);
      if (!tpl) return;
      e.preventDefault();
      body.replaceChildren(tpl.content.cloneNode(true));
      dialog.showModal();
    });

    dialog.querySelector(".cal__close").addEventListener("click", function () {
      dialog.close();
    });
    // A click on the backdrop (outside the box) closes it too.
    dialog.addEventListener("click", function (e) {
      if (e.target === dialog) dialog.close();
    });
  });
})();
