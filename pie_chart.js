/*
 * Top-10 genre popularity pie chart for tmdb_mega.csv.
 *
 * Runs in the browser (open an HTML page that loads Chart.js and PapaParse).
 * The analysis function is kept separate from the DOM code so it can also be
 * tested in Node.
 */

const TOP_N = 10;

// holds the Chart.js instance
let currentChart = null;

// Colors for the slices (one per genre). Fully opaque so slices are easy to tell apart.
const COLORS = [
  '#FF6384', '#36A2EB', '#FFCE56', '#4BC0C0', '#9966FF',
  '#FF9F40', '#C9CBCF', '#2ECC71', '#E74C3C', '#8E44AD'
];

/**
 * Count how many unique movies belong to each genre.
 *
 * The CSV has one row per (movie, actor) pair, so the same movie appears many
 * times. We keep the first row per movie id before counting genres.
 *
 * @param {Array<Object>} rows  Parsed CSV rows (PapaParse with header: true)
 * @param {number} topN         How many genres to return
 * @returns {Array<{genre: string, count: number}>} sorted high to low
 */
function getTopGenres(rows, topN = TOP_N) {
  // 1. One entry per movie
  const uniqueMovies = new Map();
  for (const row of rows) {
    if (row.id && !uniqueMovies.has(row.id)) {
      uniqueMovies.set(row.id, row);
    }
  }

  // 2. Count movies per genre. Genres are pipe-separated, e.g. "Action|Drama".
  const counts = new Map();
  for (const movie of uniqueMovies.values()) {
    if (!movie.genres) continue;
    const genres = new Set(
      movie.genres.split('|').map(g => g.trim()).filter(Boolean)
    );
    for (const genre of genres) {
      counts.set(genre, (counts.get(genre) || 0) + 1);
    }
  }

  // 3. Sort and keep the top N
  return [...counts.entries()]
    .map(([genre, count]) => ({ genre, count }))
    .sort((a, b) => b.count - a.count)
    .slice(0, topN);
}

/** Build the Chart.js config for a pie chart from the top genres. */
function buildPieConfig(topGenres) {
  return {
    type: 'pie',
    data: {
      labels: topGenres.map(g => g.genre),
      datasets: [{
        label: 'Number of movies',
        data: topGenres.map(g => g.count),
        backgroundColor: COLORS.slice(0, topGenres.length)
      }]
    },
    options: {
      responsive: true,
      plugins: {
        legend: { position: 'right' },
        title: {
          display: true,
          text: `Top ${topGenres.length} Movie Genres by Number of Titles`
        },
        tooltip: {
          callbacks: {
            // Show count and percentage in the tooltip
            label(context) {
              const total = context.dataset.data.reduce((a, b) => a + b, 0);
              const pct = ((context.parsed / total) * 100).toFixed(1);
              return `${context.label}: ${context.parsed} movies (${pct}%)`;
            }
          }
        }
      }
    }
  };
}

// ---- Browser wiring ----
if (typeof document !== 'undefined') {
  document.getElementById('csvFile').addEventListener('change', event => {
    const file = event.target.files[0];
    if (!file) return;

    Papa.parse(file, {
      header: true,
      skipEmptyLines: true,
      complete(results) {
        const topGenres = getTopGenres(results.data, TOP_N);
        console.table(topGenres);

        const canvas = document.getElementById('genreChart');
        if (currentChart) currentChart.destroy(); // avoid stacking charts
        currentChart = new Chart(canvas, buildPieConfig(topGenres));
      },
      error(err) {
        console.error('Could not parse CSV:', err);
      }
    });
  });
}

// Export for Node testing
if (typeof module !== 'undefined') {
  module.exports = { getTopGenres, buildPieConfig };
}