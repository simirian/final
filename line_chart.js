/*
 * Genre trends by release year for tmdb_mega.csv.
 *
 * One line per genre (the top 10 genres in the chosen year range).
 * Each point = number of unique movies in that genre released that year.
 *
 * Loaded alongside pie_chart.js on the same page, so every top-level name
 * here is prefixed with "trend" to avoid clashing with pie_chart.js.
 */

const TREND_START_YEAR = 2015;
const TREND_END_YEAR = 2026;
const TREND_TOP_N = 10;

const TREND_COLORS = [
  '#FF6384', '#36A2EB', '#FFCE56', '#4BC0C0', '#9966FF',
  '#FF9F40', '#C9CBCF', '#2ECC71', '#E74C3C', '#8E44AD'
];

let trendChartInstance = null; // holds the Chart.js instance

/**
 * Count unique movies per genre per release year.
 *
 * @param {Array<Object>} rows  Parsed CSV rows (PapaParse with header: true)
 * @returns {{years: number[], datasets: Array<{label: string, data: number[]}>}}
 */
function computeGenreTrends(rows) {
  // 1. One entry per movie (the CSV repeats each movie once per actor)
  const movies = new Map();
  for (const row of rows) {
    if (row.id && !movies.has(row.id)) movies.set(row.id, row);
  }

  // 2. Count movies per genre per year, and total per genre for picking the top N
  const perGenreYear = new Map(); // genre -> Map(year -> count)
  const totals = new Map();       // genre -> total count in range

  for (const movie of movies.values()) {
    const year = parseInt(movie.release_year, 10);
    if (!movie.genres || year < TREND_START_YEAR || year > TREND_END_YEAR) continue;

    const genres = new Set(movie.genres.split('|').map(g => g.trim()).filter(Boolean));
    for (const genre of genres) {
      if (!perGenreYear.has(genre)) perGenreYear.set(genre, new Map());
      const yearMap = perGenreYear.get(genre);
      yearMap.set(year, (yearMap.get(year) || 0) + 1);
      totals.set(genre, (totals.get(genre) || 0) + 1);
    }
  }

  // 3. Pick the top N genres by total count
  const topGenres = [...totals.entries()]
    .sort((a, b) => b[1] - a[1])
    .slice(0, TREND_TOP_N)
    .map(([genre]) => genre);

  // 4. One value per year (0 if a genre had no releases that year)
  const years = [];
  for (let y = TREND_START_YEAR; y <= TREND_END_YEAR; y++) years.push(y);

  const datasets = topGenres.map((genre, i) => ({
    label: genre,
    data: years.map(y => perGenreYear.get(genre).get(y) || 0),
    borderColor: TREND_COLORS[i],
    backgroundColor: TREND_COLORS[i],
    tension: 0.3,
    pointRadius: 3,
    borderWidth: 2
  }));

  return { years, datasets };
}

/** Build the Chart.js config for a multi-line trend chart. */
function buildTrendConfig({ years, datasets }) {
  return {
    type: 'line',
    data: {
      labels: years,
      datasets
    },
    options: {
      responsive: true,
      interaction: { mode: 'index', intersect: false }, // tooltip shows all genres for that year
      plugins: {
        legend: { position: 'right' },
        title: {
          display: true,
          text: `Movie Genre Trends by Release Year (${years[0]}-${years[years.length - 1]})`
        }
      },
      scales: {
        x: { title: { display: true, text: 'Release year' } },
        y: {
          title: { display: true, text: 'Number of movies' },
          beginAtZero: true,
          ticks: { precision: 0 } // whole numbers only
        }
      }
    }
  };
}

// ---- Browser wiring ----
if (typeof document !== 'undefined') {
  document.getElementById('lineCsvFile').addEventListener('change', event => {
    const file = event.target.files[0];
    if (!file) return;

    Papa.parse(file, {
      header: true,
      skipEmptyLines: true,
      complete(results) {
        const trends = computeGenreTrends(results.data);
        console.table(trends.datasets.map(d => ({ genre: d.label, total: d.data.reduce((a, b) => a + b, 0) })));

        const canvas = document.getElementById('trendChart');
        if (trendChartInstance) trendChartInstance.destroy(); // avoid stacking charts
        trendChartInstance = new Chart(canvas, buildTrendConfig(trends));
      },
      error(err) {
        console.error('Could not parse CSV:', err);
      }
    });
  });
}