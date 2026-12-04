import { useEffect, useState } from 'react';
import { Html5Qrcode, Html5QrcodeSupportedFormats } from 'html5-qrcode';
import { api } from '../api';
import { Alert, Card, Field, PageHeader } from '../components/ui';
import { fmtDateHeure, STATUTS_ARTICLE } from '../lib/format';

export default function Scanner() {
  const [code, setCode] = useState('');
  const [resultat, setResultat] = useState(null);
  const [erreur, setErreur] = useState('');
  const [chargement, setChargement] = useState(false);
  const [cameraActive, setCameraActive] = useState(false);
  const [cameraErreur, setCameraErreur] = useState('');
  const [cameras, setCameras] = useState([]);
  const [cameraId, setCameraId] = useState('');

  function messageErreurCamera(error) {
    const nom = error?.name || '';
    const detail = String(error?.message || error || '').toLowerCase();
    if (nom === 'NotAllowedError' || nom === 'SecurityError' || /permission denied|not allowed/.test(detail)) {
      return 'Accès à la caméra refusé. Autorisez la caméra dans les paramètres du navigateur, puis réessayez.';
    }
    if (nom === 'NotFoundError' || /no camera|camera.*not found|requested device not found|aucune caméra|aucune camera/.test(detail)) {
      return 'Aucune caméra disponible sur cet appareil.';
    }
    if (nom === 'NotReadableError' || nom === 'AbortError' || /could not start video source|device.*in use|camera.*busy/.test(detail)) {
      return 'La caméra est indisponible ou déjà utilisée par une autre application.';
    }
    return `Impossible de démarrer la caméra : ${error?.message || 'vérifiez les autorisations et réessayez.'}`;
  }

  async function rechercher(valeur = code) {
    const saisie = valeur.trim();
    if (!saisie) {
      setErreur('Saisissez ou scannez une référence.');
      return;
    }
    setChargement(true);
    setErreur('');
    setResultat(null);
    try {
      setResultat(await api.scannerArticle(saisie));
      setCode(saisie);
    } catch (e) {
      setErreur(e.message);
    } finally {
      setChargement(false);
    }
  }

  useEffect(() => {
    if (!cameraActive) return undefined;
    let annule = false;
    let lecteur = null;
    let demarrage = null;
    let codeLu = false;

    async function demarrer() {
      try {
        if (!navigator.mediaDevices?.getUserMedia) {
          throw new Error('La caméra nécessite un navigateur récent et une connexion sécurisée (HTTPS ou localhost).');
        }
        const autorisation = await navigator.mediaDevices.getUserMedia({
          video: true,
          audio: false,
        });
        autorisation.getTracks().forEach((track) => track.stop());
        const disponibles = await Html5Qrcode.getCameras();
        if (annule) return;
        if (!disponibles.length) {
          throw new Error('Aucune caméra disponible sur cet appareil.');
        }
        setCameras(disponibles);
        const choisie = disponibles.find((camera) => camera.id === cameraId) || disponibles[0];
        if (choisie.id !== cameraId) {
          setCameraId(choisie.id);
          return;
        }
        lecteur = new Html5Qrcode('qr-reader', {
          formatsToSupport: [Html5QrcodeSupportedFormats.QR_CODE],
          verbose: false,
        });
        demarrage = lecteur.start(
          choisie.id,
          { fps: 10, qrbox: { width: 250, height: 250 }, aspectRatio: 1 },
          (reference) => {
            if (annule || codeLu || !reference) return;
            codeLu = true;
            setCode(reference);
            setCameraActive(false);
            rechercher(reference);
          },
          () => {},
        );
        await demarrage;
      } catch (e) {
        if (!annule) setCameraErreur(messageErreurCamera(e));
        setCameraActive(false);
      }
    }

    setCameraErreur('');
    demarrer();
    return () => {
      annule = true;
      if (lecteur) {
        Promise.resolve(demarrage)
          .catch((error) => console.error('Démarrage du scanner QR interrompu :', error))
          .then(() => lecteur.isScanning ? lecteur.stop() : undefined)
          .then(() => lecteur.clear())
          .catch((error) => console.error('Arrêt du scanner QR impossible :', error));
      }
    };
  }, [cameraActive, cameraId]);

  const article = resultat?.article;

  return (
    <>
      <PageHeader titre="Scanner un article" sousTitre="Scannez le QR code ou saisissez sa référence pour consulter la fiche selon vos droits." />
      <Card>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            rechercher();
          }}
        >
          <div className="form-grille">
            <Field label="Référence de l’article">
              <input
                autoFocus
                value={code}
                onChange={(e) => setCode(e.target.value)}
                placeholder="Ex. PAO-ORD-001"
              />
            </Field>
          </div>
          <div className="form-actions">
            <button type="submit" className="btn btn-primary" disabled={chargement}>
              {chargement ? 'Recherche…' : 'Rechercher'}
            </button>
            <button
              type="button"
              className="btn"
              onClick={() => setCameraActive((active) => !active)}
            >
              {cameraActive ? 'Arrêter la caméra' : 'Scanner avec la caméra'}
            </button>
          </div>
        </form>

        {!cameraActive && cameras.length > 1 && (
          <Field label="Caméra utilisée">
            <select
              value={cameraId}
              onChange={(event) => setCameraId(event.target.value)}
            >
              {cameras.map((camera) => (
                <option key={camera.id} value={camera.id}>
                  {camera.label || `Caméra ${camera.id}`}
                </option>
              ))}
            </select>
          </Field>
        )}
        {cameraErreur && <Alert type="erreur">{cameraErreur}</Alert>}
        {cameraActive && (
          <div
            id="qr-reader"
            aria-label="Aperçu de la caméra pour scanner le QR code"
            style={{ width: '100%', maxWidth: '480px', margin: '1rem auto' }}
          />
        )}
        {erreur && <Alert type="erreur">{erreur}</Alert>}
      </Card>

      {article && (
        <Card titre={`Fiche article — ${article.ref_article}`}>
          <div className="form-grille">
            <p><strong>Référence :</strong> {article.ref_article}</p>
            <p><strong>Type :</strong> {article.type_article_nom || '—'}</p>
            <p><strong>Catégorie :</strong> {article.categorie_nom || '—'}</p>
            <p><strong>Statut :</strong> {STATUTS_ARTICLE[article.statut] || article.statut_libelle || article.statut}</p>
            <p><strong>Numéro de série :</strong> {article.num_serie || '—'}</p>
            <p><strong>Entité détentrice :</strong> {article.entite_actuelle_libelle || 'CAME'}</p>
          </div>
          <img
            src={api.qrSvgUrl(article.id)}
            alt={`Code QR de ${article.ref_article}`}
            width="150"
            height="150"
          />
          <h3>Historique des mouvements</h3>
          {!resultat.mouvements?.length ? (
            <p>Aucun mouvement enregistré.</p>
          ) : (
            <ul>
              {resultat.mouvements.map((m) => (
                <li key={m.id}>
                  {fmtDateHeure(m.date_mouvement)} — {m.type_mouvement_libelle || m.type_mouvement}
                  {m.entite_nom ? ` — ${m.entite_nom}${m.entite_sigle ? ` (${m.entite_sigle})` : ''}` : ''}
                </li>
              ))}
            </ul>
          )}
        </Card>
      )}
    </>
  );
}
