class SupportBot:
    def handle_query(self, query: str) -> str:
        if "angry" in query.lower():
            return "Routing to a human agent immediately."
        return "Here is a helpful FAQ link for your issue."

if __name__ == "__main__":
    bot = SupportBot()
    print(bot.handle_query("I need help with my account"))
    print(bot.handle_query("I am angry about this charge!"))
