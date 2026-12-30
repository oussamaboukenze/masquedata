import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import App from "./App";

// Fausse API : aucun vrai service n'est appelé pendant ces tests.
const fauxFetch = vi.fn();
let reponseMasquer: () => Response | Promise<Response>;

beforeEach(() => {
  fauxFetch.mockImplementation(async (chemin: string) =>
    chemin === "/api/config" ? Response.json({ texte_max: 50 }) : reponseMasquer(),
  );
  vi.stubGlobal("fetch", fauxFetch);
});

afterEach(() => {
  vi.unstubAllGlobals();
  fauxFetch.mockReset();
});

async function masquer(texte: string) {
  const utilisateur = userEvent.setup();
  render(<App />);
  await screen.findByText(/\/ 50 caractères/);
  await utilisateur.type(screen.getByLabelText("Texte original"), texte);
  await utilisateur.click(screen.getByRole("button", { name: "Masquer" }));
  return utilisateur;
}

test("affiche le texte masqué, les codes en évidence et le compte", async () => {
  reponseMasquer = () =>
    Response.json({
      texte: "tel [TEL_83aacd] et [CIN_12ab34] ok",
      compte: { TEL: 1, CIN: 1 },
    });
  await masquer("tel 0612345678 et AB123456 ok");

  const masque = await screen.findByTestId("masque");
  expect(masque.textContent).toBe("tel [TEL_83aacd] et [CIN_12ab34] ok");
  const codes = [...masque.querySelectorAll("mark")].map((m) => m.textContent);
  expect(codes).toEqual(["[TEL_83aacd]", "[CIN_12ab34]"]);
  screen.getByText("Téléphone : 1");
  screen.getByText("CIN : 1");

  const [chemin, options] = fauxFetch.mock.calls.at(-1)!;
  expect(chemin).toBe("/api/masquer");
  expect(JSON.parse(options.body)).toEqual({ texte: "tel 0612345678 et AB123456 ok" });
});

test("affiche un texte normal sans changement", async () => {
  reponseMasquer = () => Response.json({ texte: "Bonjour", compte: {} });
  await masquer("Bonjour");
  expect((await screen.findByTestId("masque")).textContent).toBe("Bonjour");
  screen.getByText("Aucune donnée personnelle trouvée.");
});

test("affiche le HTML comme du texte simple", async () => {
  reponseMasquer = () => Response.json({ texte: "<b>gras</b>", compte: {} });
  await masquer("<b>gras</b>");
  const masque = await screen.findByTestId("masque");
  expect(masque.textContent).toBe("<b>gras</b>");
  expect(masque.querySelector("b")).toBeNull();
});

test("copie le texte masqué", async () => {
  reponseMasquer = () => Response.json({ texte: "[TEL_83aacd]", compte: { TEL: 1 } });
  const utilisateur = await masquer("0612345678");
  await utilisateur.click(await screen.findByRole("button", { name: "Copier" }));
  await screen.findByRole("button", { name: "Copié" });
  expect(await navigator.clipboard.readText()).toBe("[TEL_83aacd]");
});

test("affiche un message si la copie échoue", async () => {
  reponseMasquer = () => Response.json({ texte: "Bonjour", compte: {} });
  const utilisateur = await masquer("Bonjour");
  vi.spyOn(navigator.clipboard, "writeText").mockRejectedValue(new Error("refusé"));
  await utilisateur.click(await screen.findByRole("button", { name: "Copier" }));
  expect((await screen.findByRole("alert")).textContent).toContain("Copie impossible");
});

test("affiche le message d'erreur du service", async () => {
  reponseMasquer = () =>
    Response.json({ detail: "Le service de détection est indisponible." }, { status: 503 });
  await masquer("tel 0612345678");
  expect((await screen.findByRole("alert")).textContent).toBe(
    "Le service de détection est indisponible.",
  );
  expect(screen.queryByTestId("masque")).toBeNull();
});

test("affiche un message si le service de masquage est arrêté", async () => {
  reponseMasquer = () => Promise.reject(new TypeError("réseau"));
  await masquer("Bonjour");
  expect((await screen.findByRole("alert")).textContent).toContain("ne répond pas");
});

test("efface l'ancien résultat quand le texte change", async () => {
  reponseMasquer = () => Response.json({ texte: "Bonjour", compte: {} });
  const utilisateur = await masquer("Bonjour");
  await screen.findByTestId("masque");
  await utilisateur.type(screen.getByLabelText("Texte original"), "!");
  expect(screen.queryByTestId("masque")).toBeNull();
});

test("bloque le bouton si le texte est vide ou trop long", async () => {
  const utilisateur = userEvent.setup();
  render(<App />);
  await screen.findByText("0 / 50 caractères");
  const bouton = screen.getByRole<HTMLButtonElement>("button", { name: "Masquer" });
  expect(bouton.disabled).toBe(true);
  await utilisateur.type(screen.getByLabelText("Texte original"), "a".repeat(51));
  expect(bouton.disabled).toBe(true);
  screen.getByText(/texte trop long/);
});
