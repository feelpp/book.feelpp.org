// Match user-facing names and CLI selectors without rewriting case paths.
window.toolboxName = (value) =>
  String(value)
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .replace(/[‐‑‒–—−]/g, '-')
    .replace(/ \((?:csm|cfd|fsi|cfpde|cfpdes|hdg)\)/g, '')
    .replace(/\bheat[\s_-]*(?:&|and)?[\s_-]*fluid\b/g, 'heatfluid')
    .replace(/\b(?:coefficient[\s_-]*form[\s_-]*pdes?|cfpdes)\b/g, 'cfpde')
    .replace(
      /\b(?:fluid[\s_-]*(?:structure|solid)[\s_-]*interaction|fsi)\b/g,
      'fsi',
    )
    .replace(
      /\b(?:thermo[\s_-]*(?:electric(?:ity)?|electrique)|joule heating)\b/g,
      'thermoelectric',
    )
    .replace(
      /\b(?:multi[\s_-]*fluid(?: flow)?|multiphase flow)\b/g,
      'multifluid',
    )
    .replace(
      /\b(?:fluid mechanics|computational fluid dynamics|cfd)\b/g,
      'fluid',
    )
    .replace(/\b(?:(?:computational )?solid mechanics|csm)\b/g, 'solid')
    .replace(/\b(?:heat transfer|transfert thermique)\b/g, 'heat')
    .replace(/\b(?:electricity|electrique|electricite)\b/g, 'electric')
    .replace(/\bhybrid(?:iz(?:able|ed))? discontinuous galerkin\b/g, 'hdg')
    .replace(/\s+/g, ' ')
    .trim()
