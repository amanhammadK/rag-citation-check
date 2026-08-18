import { z } from "zod";

export const triageTicketSchema = z.object({
    ticketText: z.string().min(1).describe("The customer support ticket text to analyze"),
    customerId: z.string().optional().describe("Optional customer ID for tracking")
});

export const suggestResponseSchema = z.object({
    ticketText: z.string().min(1).describe("The customer support ticket text to generate a response for"),
    customerId: z.string().optional().describe("Optional customer ID")
});

export const ticketStatsSchema = z.object({});
