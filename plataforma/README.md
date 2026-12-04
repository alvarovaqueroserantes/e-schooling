This is a [Next.js](https://nextjs.org) project bootstrapped with [`create-next-app`](https://nextjs.org/docs/app/api-reference/cli/create-next-app).

## Getting Started

First, run the development server:

```bash
npm run dev
# or
yarn dev
# or
pnpm dev
# or
bun dev
```

Open [http://localhost:3000](http://localhost:3000) with your browser to see the result.

You can start editing the page by modifying `app/page.tsx`. The page auto-updates as you edit the file.

This project uses [`next/font`](https://nextjs.org/docs/app/building-your-application/optimizing/fonts) to automatically optimize and load [Geist](https://vercel.com/font), a new font family for Vercel.

## Where it finds the BFF

`NEXT_PUBLIC_ESCHOOLING_API` is read when the product is built, not when it runs:

- unset, or any address: the BFF is called at that address, `http://localhost:5056` by default;
- `same-origin`: the BFF is called with relative `/api/...` URLs, as behind the Cloudflare Worker in the LIVE stack.

To try the one-origin setup with `next dev`, run it with `ESCHOOLING_DEV_PROXY=1 NEXT_PUBLIC_ESCHOOLING_API=same-origin`. The development server then forwards `/api/*` and `/learn/*` to `http://localhost:5056`. Production builds never include these rewrites. See `e-schooling/decisions/034-serving-the-app-to-the-internet.md`.

## Learn More

To learn more about Next.js, take a look at the following resources:

- [Next.js Documentation](https://nextjs.org/docs) - learn about Next.js features and API.
- [Learn Next.js](https://nextjs.org/learn) - an interactive Next.js tutorial.

You can check out [the Next.js GitHub repository](https://github.com/vercel/next.js) - your feedback and contributions are welcome!

## Deploy on Vercel

The easiest way to deploy your Next.js app is to use the [Vercel Platform](https://vercel.com/new?utm_medium=default-template&filter=next.js&utm_source=create-next-app&utm_campaign=create-next-app-readme) from the creators of Next.js.

Check out our [Next.js deployment documentation](https://nextjs.org/docs/app/building-your-application/deploying) for more details.
