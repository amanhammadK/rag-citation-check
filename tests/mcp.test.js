import { SupportBotServer } from "../src/mcpServer.js";

describe("SupportBotServer", () => {
    let serverInstance;

    beforeEach(() => {
        serverInstance = new SupportBotServer();
    });

    it("should initialize server", () => {
        expect(serverInstance.getServer()).toBeDefined();
    });
});
