import { useEffect, useState } from "react";
import "./App.css";

type Resultat = { texte: string; compte: Record<string, number> };

const NOMS: Record<string, string> = {
  EMAIL: "E-mail",
  TEL: "Téléphone",
  CIN: "CIN",
  RIB: "RIB",
};
const CODE = /(\[(?:EMAIL|TEL|CIN|RIB)_[0-9a-f]{6}\])/;
const EN_PANNE = "Le service de masquage ne répond pas. Vérifiez qu'il est démarré, puis réessayez.";

// Appelle l'API et retourne le JSON, ou lance une erreur avec un message clair.
async function appelerApi(chemin: string, options?: RequestInit) {
  const reponse = await fetch(chemin, options).catch(() => null);
  const corps = await reponse?.json().catch(() => null);
  if (!reponse?.ok || !corps) throw new Error(corps?.detail ?? EN_PANNE);
  return corps;
}

// Découpe le texte masqué : un morceau sur deux est un code, à mettre en évidence.
function TexteMasque({ texte }: { texte: string }) {
  return texte.split(CODE).map((morceau, i) =>
    i % 2 === 1 ? (
      <mark key={i} className={morceau.slice(1, morceau.indexOf("_"))}>
        {morceau}
      </mark>
    ) : (
      morceau
    ),
  );
}

export default function App() {
  const [texte, setTexte] = useState("");
  const [texteMax, setTexteMax] = useState<number | null>(null);
  const [resultat, setResultat] = useState<Resultat | null>(null);
  const [erreur, setErreur] = useState("");
  const [enCours, setEnCours] = useState(false);
  const [copie, setCopie] = useState(false);

  useEffect(() => {
    appelerApi("/api/config")
      .then((config) => setTexteMax(config.texte_max))
      .catch((e: Error) => setErreur(e.message));
  }, []);

  const longueur = [...texte].length; // compte un emoji comme un seul caractère
  const tropLong = texteMax !== null && longueur > texteMax;

  function changerTexte(nouveau: string) {
    setTexte(nouveau);
    setResultat(null); // l'ancien résultat ne correspond plus au texte
    setErreur("");
  }

  async function masquer() {
    setEnCours(true);
    setErreur("");
    setResultat(null);
    setCopie(false);
    try {
      const reponse = await appelerApi("/api/masquer", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ texte }),
      });
      setResultat(reponse);
    } catch (e) {
      setErreur((e as Error).message);
    }
    setEnCours(false);
  }

  async function copier() {
    try {
      await navigator.clipboard.writeText(resultat!.texte);
      setCopie(true);
    } catch {
      setErreur("Copie impossible. Sélectionnez le texte masqué et copiez-le à la main.");
    }
  }

  return (
    <main>
      <header>
        <h1>MasqueData</h1>
        <p>Remplacez les données personnelles par des codes avant de partager un texte.</p>
      </header>

      {erreur && (
        <p className="erreur" role="alert">
          {erreur}
        </p>
      )}

      <div className="feuille">
        <section>
          <label htmlFor="texte">Texte original</label>
          <textarea
            id="texte"
            value={texte}
            onChange={(e) => changerTexte(e.target.value)}
            readOnly={enCours}
            spellCheck={false}
            placeholder="Collez votre texte ici"
          />
          <div className="actions">
            <span className={tropLong ? "trop-long" : ""}>
              {longueur}
              {texteMax !== null && ` / ${texteMax}`} caractères
              {tropLong && " : texte trop long"}
            </span>
            <button onClick={masquer} disabled={enCours || tropLong || !texte.trim()}>
              {enCours ? "Masquage…" : "Masquer"}
            </button>
          </div>
        </section>

        <section aria-live="polite">
          <h2>Texte masqué</h2>
          {resultat ? (
            <>
              <p className="masque" data-testid="masque">
                <TexteMasque texte={resultat.texte} />
              </p>
              <ul>
                {Object.entries(resultat.compte).map(([type, nombre]) => (
                  <li key={type} className={type}>
                    {NOMS[type] ?? type} : {nombre}
                  </li>
                ))}
              </ul>
              {Object.keys(resultat.compte).length === 0 && <p>Aucune donnée personnelle trouvée.</p>}
              <div className="actions">
                <span>Relisez avant de partager.</span>
                <button onClick={copier}>{copie ? "Copié" : "Copier"}</button>
              </div>
            </>
          ) : (
            <p className="vide">Le résultat s'affichera ici.</p>
          )}
        </section>
      </div>
    </main>
  );
}
