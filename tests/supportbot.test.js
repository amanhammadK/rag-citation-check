import { generateReply } from "../src/supportbot.js";

describe("SupportBot Logic", () => {
    it("should generate a reply for a billing issue", () => {
        const result = generateReply({
            ticketId: "TICKET-123",
            customerMessage: "I need a refund",
            tone: "empathetic"
        });
        expect(result.ticketId).toBe("TICKET-123");
        expect(result.issueCategory).toBe("billing");
        expect(result.suggestedReply).toContain("billing specialist");
    });
});
