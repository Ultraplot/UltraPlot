import { defineCollection, z } from "astro:content";
import { glob } from "astro/loaders";

const docs = defineCollection({
  loader: glob({ pattern: "**/*.md", base: "./src/content/docs" }),
  schema: z.object({
    title: z.string(),
    description: z.string().default(""),
    section: z.string().default("Reference"),
    order: z.number().default(100),
  }),
});

const guides = defineCollection({
  loader: glob({ pattern: "**/*.mdx", base: "./src/content/guides" }),
  schema: z.object({
    title: z.string(),
    description: z.string().default(""),
    section: z.string().default("Guides"),
    order: z.number().default(100),
    slug: z.string().optional(),
    sourceFile: z.string().optional(),
    figureCount: z.number().default(0),
  }),
});

export const collections = { docs, guides };
