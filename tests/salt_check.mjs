// The salt rule, run through the app's own findCompound with a recorded PubChem instead of a
// reimplementation of it. Rebuilding the decision in the test is how two of this week's
// measurements came back confidently wrong, so the fetch is faked and the code under test is
// the code that ships.
import { readFileSync } from "node:fs";

const cases = JSON.parse(readFileSync(0, "utf8"));
const current = { records: {}, parent: null, whole: null };

globalThis.fetch = async (url) => {
  const ok = (body) => ({ ok: true, status: 200, json: async () => body });
  if (url.includes("/cids/JSON")) {
    const cid = url.includes("cids_type=parent") ? current.parent : current.whole;
    return cid ? ok({ IdentifierList: { CID: [cid] } }) : { ok: true, status: 404 };
  }
  const ids = decodeURIComponent(url).match(/compound\/cid\/([\d,]+)\//)[1].split(",");
  return ok({ PropertyTable: { Properties: ids.map((id) => current.records[id]) } });
};

const { findCompound } = await import("../web/js/lookup.js");

const out = [];
for (const c of cases) {
  Object.assign(current, { records: c.records, parent: c.parent, whole: c.whole });
  const drugs = new Set((c.drugs ?? []).map((d) => d.toLowerCase()));
  // the gate answers with our own name for the parent, never a bare yes, because the
  // caller needs to know what to call the substance it just folded to
  const knownDrug = async (title) => (drugs.has(String(title).toLowerCase())
    ? String(title).toLowerCase() : "");
  const got = await findCompound(c.typed, { knownDrug: c.gate === false ? null : knownDrug });
  out.push({ cid: got.cid, title: got.props.Title, ourName: got.ourName,
             kept: got.substance?.kept ?? null,
             dropped: got.substance?.dropped ?? [] });
}
console.log(JSON.stringify(out));
