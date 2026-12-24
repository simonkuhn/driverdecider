// Made-up cars for the browser tests that check numbers (cost breakdown, sorting, price cap). The real data.js
// changes whenever the Google Sheet syncs, so tests that need exact figures load this file instead.
(() => {
  const base = {
    "Size": "Compact", "Body style": "Sedan", "Gas/Hybrid": "Gas (regular)", "Drive": "Front-wheel drive",
    "Engine": "1.8L 4-cyl", "Transmission": "Automatic (CVT)", "NHTSA stars": "5 stars", "IIHS award": "Top Safety Pick",
    "Reliability (High/Med/Low)": "High", "Safety level (High/Med/Low)": "High", "CR reliability (0-100)": 70,
    "CR owner satisfaction (0-100)": 60, "Combined MPG": 30, "Number for sale (Autotrader)": 40, "Power level": "Med",
    "Summary": "A made-up car for testing.",
  };
  const car = (id, title, rows) => ({
    id, title, brand: "Testmake", gen: "1st generation", ext: "img/none.jpg", card: "img/none.jpg", int: "img/none.jpg",
    tone: "#2a2f33", contain: false, credExt: "", credInt: "", make: "testmake", model: id, kbbModel: id, iihs: null,
    nhtsa: title.toUpperCase(), crModel: id, cg: "", cs: null,
    rows: rows.map((r) => ({ ...base, Brand: "Testmake", Model: title, Description: "1st gen. Sedan. 1.8L, CVT", variant: "", ...r })),
  });
  window.CARS = [
    // 2014: 10,000 x 1.11875 = 11,187.5 -> 11,188; fuel 5 x 2,000; repairs 5 x 1.3 x 800 = 5,200; total 26,388
    // 2015: the three parts round to 8,956 + 10,000 + 4,557 = 23,513 but the total is 23,512, so one dollar comes off
    car("alpha", "Alpha", [
      { Year: 2014, "KBB private party $": 10000, "5-year cost $": 26388, "Annual fuel $": 2000, "Annual repair cost $": 500,
        "Annual maintenance $": 300, "Annual insurance $": 5000, "Priced miles": 100000, "Top pick": "Yes" },
      { Year: 2015, "KBB private party $": 8005, "5-year cost $": 23512, "Annual fuel $": 2000, "Annual repair cost $": 401,
        "Annual maintenance $": 300, "Annual insurance $": null },
    ]),
    car("beta", "Beta", [
      { Year: 2013, "KBB private party $": 7000, "5-year cost $": 20000, "Annual fuel $": 1500, "Annual repair cost $": 400,
        "Annual maintenance $": 300, "Annual insurance $": 4000, "Combined MPG": 40 },
    ]),
    car("gamma", "Gamma", [
      { Year: 2016, "KBB private party $": 10500, "5-year cost $": 30000, "Annual fuel $": 2500, "Annual repair cost $": 600,
        "Annual maintenance $": 300, "Annual insurance $": 1000 },
    ]),
  ];
  window.CARS_EXTRA = ["Priced miles"];
})();
