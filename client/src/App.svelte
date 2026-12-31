<script lang="ts">
  import ChatLayout from './lib/components/ChatLayout.svelte';

  interface Message {
    role: 'user' | 'assistant';
    content: string;
    isError?: boolean;
  }

  const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000';
  let messages = $state<Message[]>([]);
  let isLoading = $state(false);

  async function sendMessage(query: string) {
    // Prepare History
    const history = messages
      .filter(m => !m.isError)
      .slice(-10) // The server only uses the most recent turns
      .map(m => ({
        role: m.role,
        content: m.content
      }));

    console.log("Debug - Sending Payload:", { query, history });

    // Optimistic UI Update
    messages = [...messages, { role: 'user', content: query }];
    isLoading = true;
    let errorText = 'Sorry, something went wrong. Please try again.';

    try {
      const response = await fetch(`${API_URL}/chat`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ query, history }),
      });

      if (!response.ok) {
        // For 429 and 5xx errors, detail is a message written for visitors
        const body = await response.json().catch(() => null);
        if (typeof body?.detail === 'string') errorText = body.detail;
        throw new Error(`Server Error: ${response.status}`);
      }

      const data = await response.json();
      
      // Handle Response
      if (!data.answer) throw new Error("No answer received from backend");

      messages = [...messages, { role: 'assistant', content: '' }];
      
      const fullText = data.answer;
      let currentContent = '';
      
      // Fake Streaming Effect
      const tokens = fullText.split(/(?=[\s\S])/);
      for (const char of tokens) {
        await new Promise(r => setTimeout(r, 10)); // 10ms delay
        currentContent += char;
        // Update the last message
        messages[messages.length - 1].content = currentContent;
      }
    } catch (error) {
      console.error('Chat Error:', error);
      messages = [...messages, { role: 'assistant', content: errorText, isError: true }];
    } finally {
      isLoading = false; // Always re-enable the input
    }
  }
</script>

<ChatLayout {messages} {isLoading} onSend={sendMessage} />
