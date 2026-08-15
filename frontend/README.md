# Rising Star: Music Mogul — Frontend

Frontend Expo/React Native do simulador musical Rising Star.

## Requisitos

- Node.js 20.19 ou 22 LTS
- npm 10
- backend local ou remoto configurado por `EXPO_PUBLIC_BACKEND_URL`

## Instalação reproduzível

```bash
npm ci
```

O projeto usa exclusivamente npm e `package-lock.json`. Não use Yarn ou pnpm neste repositório.

## Desenvolvimento

```bash
npm start
npm run web
npm run android
npm run ios
```

## Gates de qualidade

```bash
npm run qa:quality
```

Valida lockfile, configuração, orçamento de tipagem, TypeScript, ESLint e compatibilidade Expo.

## Gate completo de build

```bash
npm run qa:build
```

Além dos checks de qualidade, executa Expo Doctor, export Web, export Android e verificação de prebuild Android num diretório temporário.

## Política de tipagem

Contratos de API e verdade canónica ficam em `src/contracts/`. Esses módulos, `src/api.ts`, `src/canonicalTruth.ts`, eventos e releases têm orçamento zero para `any`. Os arquivos legados são controlados por `type-safety-budget.json`: a dívida pode diminuir, mas não pode crescer.
