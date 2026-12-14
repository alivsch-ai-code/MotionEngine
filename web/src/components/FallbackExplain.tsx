// Background section of the fallback page: terms, invariant, pipeline, standards, methods,
// validation, limits and sources. All prose lives in the "fallback" locale namespace (EN/DE);
// the source list itself is bibliographic data (titles, DOIs, URLs) and stays untranslated.
import { memo } from "react";
import { useTranslation } from "react-i18next";

const TERMS = ["ddt", "mrm", "mrc", "path", "emergency"] as const;
const PIPELINE = ["sensors", "world", "candidates", "filters", "monitor", "trajectory"] as const;
const STANDARDS = ["j3016", "r157", "iso26262", "iso21448", "iso8800", "iso5083", "ul4600", "ieee2846", "unece"] as const;
const METHODS = ["parallel", "sampling", "mpc", "reachability", "cbf", "contingency", "simplex"] as const;
const LIMITS = ["l1", "l2", "l3", "l4", "l5", "l6", "l7"] as const;
const TRY = ["t1", "t2", "t3", "t4", "t5"] as const;

// Sources S1-S28 of the research report behind this page (fallback paths, 14 Dec 2026).
const SOURCES: { id: string; label: string; href: string }[] = [
  { id: "S1", label: "SAE J3016 MRC definition, cited in: Minimal Risk Maneuvers of Automated Vehicles, MDPI 2023", href: "https://www.mdpi.com/2313-576X/9/1/7" },
  { id: "S2", label: "UNECE FRAV, Common Functional Performance Requirements (FRAV-02-15)", href: "https://wiki.unece.org/download/attachments/92013878/FRAV-02-15.pdf?api=v2" },
  { id: "S3", label: "Stolte et al. on ISO/TR 4804, safe state vs. MRC", href: "https://d-nb.info/1268108790/34" },
  { id: "S4", label: "UNECE FRAV-01-08 (MRM vs. emergency maneuver)", href: "https://wiki.unece.org/download/attachments/87622238/FRAV-01-08.pdf?api=v2" },
  { id: "S5", label: "IEEE 2846 Working Group, scope and overview", href: "https://sagroups.ieee.org/2846/" },
  { id: "S6", label: "Stolte et al. (2022), fault-tolerance taxonomy, DOI 10.1109/TIV.2021.3129933", href: "https://arxiv.org/abs/2106.11042v2" },
  { id: "S7", label: "Shalev-Shwartz, Shammah & Shashua (2017), Responsibility-Sensitive Safety, arXiv:1708.06374", href: "https://arxiv.org/pdf/1708.06374" },
  { id: "S8", label: "ISO, ISO/TS 5083:2025 catalogue and scope", href: "https://www.iso.org/standard/81920.html" },
  { id: "S9", label: "UNECE UN R157 amendment documents (MRM, 4.0 m/s², MRM lane change)", href: "https://wiki.unece.org/download/attachments/136446553/UNR157-11-05.pdf?api=v2" },
  { id: "S10", label: "ATIC, UN R157 Automated Lane Keeping Systems (summary)", href: "https://www.atic-ts.com/certification-service/european-automated-lane-keeping-systems-r157/" },
  { id: "S11", label: "UNECE, Proposal for a new UN Regulation on ADS, ECE/TRANS/WP.29/GRVA/2026/3 (draft)", href: "https://wiki.unece.org/download/attachments/310575388/ECE-TRANS-WP.29-GRVA-2026-03.pdf?api=v2" },
  { id: "S12", label: "Connected Automated Driving, UNECE GRVA adopts draft global regulation on ADS, 13 Feb 2026", href: "https://www.connectedautomateddriving.eu/blog/unece-grva-adopts-draft-global-regulation-on-automated-driving-systems/" },
  { id: "S13", label: "ISO, ISO 21448 (SOTIF) scope", href: "https://www.iso.org/standard/93071.html" },
  { id: "S14", label: "ISO/PAS 8800:2024 abstract and metadata", href: "https://connect.snv.ch/en/isopas-8800-2024-3" },
  { id: "S15", label: "UL 4600, 3rd edition, scope summary", href: "https://store.accuristech.com/standards/ul-4600?product_id=3048268" },
  { id: "S16", label: "Heikkilä (VTT), Safety Case procedure & ANSI/UL 4600, 2021", href: "https://cris.vtt.fi/ws/portalfiles/portal/43567116/2021_01_15_UL4600_FIMA_workshop.pdf" },
  { id: "S17", label: "Pek, Manzinger, Koschi & Althoff (2020), online verification, DOI 10.1038/s42256-020-0225-y", href: "https://doi.org/10.1038/s42256-020-0225-y" },
  { id: "S18", label: "Klischat & Althoff, multi-step reachable-set computation", href: "https://mediatum.ub.tum.de/doc/1545516/fmijeflnxqwudboom8v02c3v1.Klischat-2020-ITSC-1.pdf" },
  { id: "S19", label: "Ames et al. (2019), Control Barrier Functions, arXiv:1903.11199", href: "https://arxiv.org/pdf/1903.11199" },
  { id: "S20", label: "Rhinehart et al. (2021), Contingencies from Observations (preprint)", href: "https://arxiv.org/abs/2104.10558" },
  { id: "S21", label: "Mustafa et al. (2024), risk-aware contingency planning, DOI 10.1109/TIV.2024.3411530", href: "https://doi.org/10.1109/TIV.2024.3411530" },
  { id: "S22", label: "Wang, He & Althoff, contingency planning with mixed-integer programming", href: "https://mediatum.ub.tum.de/download/1850738/1850738.pdf" },
  { id: "S23", label: "Krook et al. (2019), formal verification of a safe-stop supervisor, ICRA", href: "https://web-test.research.chalmers.se/publication/515019/file/515019_Fulltext.pdf" },
  { id: "S24", label: "Duerr et al., fail-safe emergency-stop maneuver optimization, arXiv:2405.08401", href: "https://arxiv.org/pdf/2405.08401" },
  { id: "S25", label: "Shi et al., grid-centric traffic scenario perception (review)", href: "https://arxiv.org/abs/2303.01212" },
  { id: "S26", label: "Fail-operational control architecture and dead reckoning for positioning failures, Sensors 20(2):442 (2020)", href: "https://www.mdpi.com/1424-8220/20/2/442" },
  { id: "S27", label: "Brettin, Salem, Hans & Maurer (2026), teleoperation ODD based on MRM capability (preprint)", href: "https://arxiv.org/pdf/2605.29818" },
  { id: "S28", label: "Kalra & Paddock (2016), Driving to Safety, RAND RR-1478, DOI 10.7249/RR1478", href: "https://www.rand.org/pubs/research_reports/RR1478.html" },
];

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="card">
      <div className="card__header"><h2>{title}</h2></div>
      <div className="card__body stack explain">{children}</div>
    </section>
  );
}

function FallbackExplainImpl() {
  const { t } = useTranslation(["fallback", "common"]);
  return (
    <div className="stack stack--lg">
      <Section title={t("explain.title")}>
        <p>{t("explain.intro")}</p>
        <h3>{t("explain.terms.title")}</h3>
        <div className="table-wrap">
          <table className="table explain-table">
            <tbody>
              {TERMS.map((k) => (
                <tr key={k}>
                  <th scope="row">{t(`explain.terms.${k}.term`)}</th>
                  <td>{t(`explain.terms.${k}.text`)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <h3>{t("explain.invariant.title")}</h3>
        <p>{t("explain.invariant.text")}</p>
        <p className="explain-here">{t("explain.invariant.here")}</p>
      </Section>

      <Section title={t("explain.pipeline.title")}>
        <p>{t("explain.pipeline.intro")}</p>
        <ol className="pipeline">
          {PIPELINE.map((k) => (
            <li key={k}>
              <strong>{t(`explain.pipeline.${k}.title`)}</strong>
              <p>{t(`explain.pipeline.${k}.text`)}</p>
            </li>
          ))}
        </ol>
        <h3>{t("explain.states.title")}</h3>
        <p>{t("explain.states.text")}</p>
        <h3>{t("explain.mrcSafe.title")}</h3>
        <p>{t("explain.mrcSafe.text")}</p>
        <h3>{t("explain.arch.title")}</h3>
        <p>{t("explain.arch.text")}</p>
      </Section>

      <Section title={t("explain.standards.title")}>
        <p>{t("explain.standards.intro")}</p>
        <div className="table-wrap">
          <table className="table explain-table">
            <thead>
              <tr><th scope="col">{t("explain.standards.colName")}</th><th scope="col">{t("explain.standards.colRole")}</th></tr>
            </thead>
            <tbody>
              {STANDARDS.map((k) => (
                <tr key={k}>
                  <th scope="row">{t(`explain.standards.${k}.name`)}</th>
                  <td>{t(`explain.standards.${k}.text`)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Section>

      <Section title={t("explain.methods.title")}>
        <p>{t("explain.methods.intro")}</p>
        <div className="table-wrap">
          <table className="table explain-table">
            <thead>
              <tr><th scope="col">{t("explain.methods.colMethod")}</th><th scope="col">{t("explain.methods.colIdea")}</th></tr>
            </thead>
            <tbody>
              {METHODS.map((k) => (
                <tr key={k}>
                  <th scope="row">{t(`explain.methods.${k}.name`)}</th>
                  <td>{t(`explain.methods.${k}.text`)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <h3>{t("explain.validation.title")}</h3>
        <p>{t("explain.validation.text")}</p>
      </Section>

      <Section title={t("explain.try.title")}>
        <ul className="explain-list">
          {TRY.map((k) => <li key={k}>{t(`explain.try.${k}`)}</li>)}
        </ul>
        <h3>{t("explain.limits.title")}</h3>
        <ul className="explain-list">
          {LIMITS.map((k) => <li key={k}>{t(`explain.limits.${k}`)}</li>)}
        </ul>
      </Section>

      <Section title={t("explain.sources.title")}>
        <p>{t("explain.sources.intro")}</p>
        <ol className="sources">
          {SOURCES.map((s) => (
            <li key={s.id}>
              <span className="mono subtle">[{s.id}]</span>{" "}
              <a href={s.href} target="_blank" rel="noreferrer">{s.label}</a>
            </li>
          ))}
        </ol>
        <p className="subtle">{t("explain.sources.note")}</p>
      </Section>
    </div>
  );
}

export const FallbackExplain = memo(FallbackExplainImpl);
