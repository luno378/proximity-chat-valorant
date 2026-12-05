import { viteBundler } from '@vuepress/bundler-vite'
import { defineUserConfig } from 'vuepress'
import { plumeTheme } from 'vuepress-theme-plume'

// En ligne (GitHub Pages) le site est dans un sous-dossier : DOC_BASE=/proximity-chat-valorant/
// En local (npm run dev) : à la racine.
const base = (process.env.DOC_BASE ?? '/') as `/${string}/`

export default defineUserConfig({
  base,
  lang: 'fr-FR',
  title: 'Proximity Chat',
  description: 'Chat vocal de proximité pour Valorant, avec Mumble',
  head: [['link', { rel: 'icon', type: 'image/svg+xml', href: `${base}logo.svg` }]],
  bundler: viteBundler(),
  theme: plumeTheme({
    logo: '/logo.svg',
    appearance: 'dark',
    autoFrontmatter: false,
    readingTime: false,
    createTime: false,
    contributors: false,
    lastUpdated: false,
    footer: {
      message: 'Proximity Chat Valorant · projet perso, non affilié à Riot Games',
      copyright: 'Forme de la doc inspirée de celle du <a href="https://doc.uhcworld.fr/loup-garou/" target="_blank" rel="noopener">Loup-Garou UHC d’UHC World</a> · thème <a href="https://theme-plume.vuejs.press/" target="_blank" rel="noopener">Plume</a> par pengzhanbo',
    },
    markdown: { mermaid: true, chartjs: true, field: true, timeline: true },
    navbar: [
      { text: 'Accueil', link: '/', icon: 'mdi:home' },
      { text: 'Démarrage rapide', link: '/guide/demarrage-rapide/', icon: 'mdi:rocket-launch' },
      {
        text: 'Guides',
        icon: 'mdi:book-open-variant',
        items: [
          { text: 'Panneau de contrôle', link: '/guide/utilisation/panneau/' },
          { text: 'Simulateur', link: '/guide/utilisation/simulateur/' },
          { text: 'Dépannage', link: '/guide/depannage/' },
        ],
      },
      { text: 'Commandes', link: '/guide/commandes/', icon: 'mdi:console' },
    ],
    collections: [
      {
        type: 'doc',
        dir: 'guide',
        title: 'Proximity Chat',
        sidebar: [
          {
            text: 'Proximity Chat',
            icon: 'noto:headphone',
            items: [
              { text: 'Présentation', link: '/guide/', icon: 'noto:direct-hit' },
              { text: 'Démarrage rapide', link: '/guide/demarrage-rapide/', icon: 'noto:rocket' },
              { text: 'Recommandations', link: '/guide/recommandations/', icon: 'noto:scroll' },
              {
                text: 'Installation',
                icon: 'noto:toolbox',
                collapsed: false,
                items: [
                  { text: 'Côté joueur', link: '/guide/installation/joueur/', icon: 'noto:video-game' },
                  { text: 'Installer (organisateur)', link: '/guide/installation/organisateur/', icon: 'noto:toolbox' },
                  { text: 'Côté observateur (détails)', link: '/guide/installation/observateur/', icon: 'noto:eye' },
                ],
              },
              {
                text: 'Avec Mumble (autre méthode)',
                icon: 'noto:studio-microphone',
                collapsed: true,
                items: [
                  { text: 'Serveur Mumble', link: '/guide/installation/serveur-mumble/', icon: 'noto:studio-microphone' },
                  { text: 'Joueur avec Mumble', link: '/guide/installation/joueur-mumble/', icon: 'noto:headphone' },
                ],
              },
              { text: 'Commandes', link: '/guide/commandes/', icon: 'noto:gear' },
            ],
          },
          {
            text: 'Pendant la partie',
            icon: 'noto:crossed-swords',
            items: [
              { text: 'Panneau de contrôle', link: '/guide/utilisation/panneau/', icon: 'noto:control-knobs', badge: { text: 'NEW', type: 'tip' } },
              { text: 'Modes et morts', link: '/guide/utilisation/modes/', icon: 'noto:skull' },
              { text: 'Simulateur', link: '/guide/utilisation/simulateur/', icon: 'noto:test-tube' },
              { text: "Couleurs d'équipe", link: '/guide/utilisation/couleurs/', icon: 'noto:artist-palette' },
            ],
          },
          {
            text: 'Comment ça marche',
            icon: 'noto:light-bulb',
            items: [
              { text: 'Lire la minimap', link: '/guide/fonctionnement/minimap/', icon: 'noto:world-map' },
              { text: 'Son et distances', link: '/guide/fonctionnement/son/', icon: 'noto:speaker-high-volume' },
              { text: 'Réseau', link: '/guide/fonctionnement/reseau/', icon: 'noto:satellite-antenna' },
              { text: 'Données et vie privée', link: '/guide/fonctionnement/donnees/', icon: 'noto:locked' },
            ],
          },
          {
            text: 'Aide',
            icon: 'noto:books',
            items: [
              { text: 'Dépannage', link: '/guide/depannage/', icon: 'noto:wrench' },
              { text: 'Historique des versions', link: '/guide/historique/', icon: 'noto:bookmark-tabs' },
            ],
          },
        ],
      },
    ],
  }),
})
