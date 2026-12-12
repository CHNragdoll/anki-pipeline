// Ordinary examples carry alignment IDs, but only sense examples mark target chunks.
(function (doc) {
  for (const row of doc.querySelectorAll("li.example-card")) {
    const ids = new Set();
    const chunks = row.querySelectorAll(".card-chunk[data-chunk-ids]");
    for (const chunk of chunks) {
      if (chunk.closest("mark.target-word") || chunk.querySelector("mark.target-word")) {
        for (const id of chunk.dataset.chunkIds.split(/\s+/)) if (id) ids.add(id);
      }
    }
    for (const chunk of chunks) {
      if (chunk.dataset.chunkIds.split(/\s+/).some(id => ids.has(id))) {
        chunk.classList.add("rb-target-chunk");
      }
    }
  }
})(document);
