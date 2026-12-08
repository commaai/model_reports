// plotly.py reports initialize independent charts with (id, data, layout, config).
// The Pages build stores those same arguments together in a gzipped JSON file.
(async function renderPlots(url) {
  const response = await fetch(url);
  if (!response.ok) throw new Error(`Could not load plot data: HTTP ${response.status}`);
  const stream = response.body.pipeThrough(new DecompressionStream("gzip"));
  const plots = await new Response(stream).json();

  window.PLOTLYENV = window.PLOTLYENV || {};
  for (const [id, args] of plots) {
    const element = document.getElementById(id);
    if (element) Plotly.newPlot(element, ...args);
  }
})(document.currentScript.dataset.plots).catch(console.error);
