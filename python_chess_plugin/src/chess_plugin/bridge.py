"""
JSON-RPC bridge for communication with Rust host application.

This module implements a simple JSON-RPC protocol over stdin/stdout
for subprocess communication between the Rust host and Python plugin.
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from enum import Enum
from typing import Any, Callable


class MessageType(Enum):
    """JSON-RPC message types."""

    REQUEST = "request"
    RESPONSE = "response"
    ERROR = "error"
    PROGRESS = "progress"


@dataclass
class JSONRPCRequest:
    """JSON-RPC request message."""

    id: str
    method: str
    params: dict[str, Any]

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> JSONRPCRequest:
        """Parse request from dictionary."""
        return cls(id=data.get("id", ""), method=data.get("method", ""), params=data.get("params", {}))

    def to_dict(self) -> dict[str, Any]:
        """Serialize to dictionary."""
        return {"id": self.id, "method": self.method, "params": self.params}


@dataclass
class JSONRPCResponse:
    """JSON-RPC response message."""

    id: str
    result: Any = None
    error: str | None = None
    progress: float | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize to dictionary."""
        data: dict[str, Any] = {"id": self.id}

        if self.error is not None:
            data["error"] = self.error
        else:
            data["result"] = self.result

        if self.progress is not None:
            data["progress"] = self.progress

        return data


class Bridge:
    """
    JSON-RPC bridge for stdin/stdout communication.

    Handles message serialization, deserialization, and method dispatch.
    """

    def __init__(self) -> None:
        """Initialize bridge with empty method registry."""
        self.methods: dict[str, Callable[[dict[str, Any]], Any]] = {}
        self.running = False

    def register_method(self, name: str, handler: Callable[[dict[str, Any]], Any]) -> None:
        """
        Register a method handler.

        Args:
            name: Method name (e.g., "analyze", "configure")
            handler: Callable that takes params dict and returns result
        """
        self.methods[name] = handler

    def send_message(self, message: dict[str, Any]) -> None:
        """
        Send a message to stdout.

        Args:
            message: Dictionary to serialize as JSON
        """
        try:
            json_str = json.dumps(message)
            # Write to stdout with newline delimiter
            sys.stdout.write(json_str + "\n")
            sys.stdout.flush()
        except Exception as e:
            # Log to stderr (doesn't interfere with JSON-RPC on stdout)
            sys.stderr.write(f"Error sending message: {e}\n")
            sys.stderr.flush()

    def send_response(self, response: JSONRPCResponse) -> None:
        """
        Send a response message.

        Args:
            response: JSONRPCResponse object
        """
        self.send_message(response.to_dict())

    def send_progress(self, request_id: str, progress: float) -> None:
        """
        Send progress update.

        Args:
            request_id: ID of the request being processed
            progress: Progress percentage (0-100)
        """
        self.send_message({"id": request_id, "progress": progress})

    def send_error(self, request_id: str, error: str) -> None:
        """
        Send error response.

        Args:
            request_id: ID of the request that failed
            error: Error message
        """
        response = JSONRPCResponse(id=request_id, error=error)
        self.send_response(response)

    def read_message(self) -> dict[str, Any] | None:
        """
        Read a message from stdin.

        Returns:
            Parsed JSON dictionary, or None if EOF/error
        """
        try:
            line = sys.stdin.readline()
            if not line:
                return None  # EOF

            return json.loads(line.strip())
        except json.JSONDecodeError as e:
            sys.stderr.write(f"JSON decode error: {e}\n")
            sys.stderr.flush()
            return None
        except Exception as e:
            sys.stderr.write(f"Error reading message: {e}\n")
            sys.stderr.flush()
            return None

    async def handle_request(self, request: JSONRPCRequest) -> JSONRPCResponse:
        """
        Handle a single request by dispatching to registered method.

        Args:
            request: Parsed request object

        Returns:
            Response object with result or error
        """
        method_name = request.method

        if method_name not in self.methods:
            return JSONRPCResponse(id=request.id, error=f"Unknown method: {method_name}")

        try:
            handler = self.methods[method_name]
            # Call handler (may be async)
            if hasattr(handler, "__call__"):
                import asyncio

                if asyncio.iscoroutinefunction(handler):
                    result = await handler(request.params)
                else:
                    result = handler(request.params)

                return JSONRPCResponse(id=request.id, result=result)
            else:
                return JSONRPCResponse(id=request.id, error="Handler is not callable")
        except Exception as e:
            # Catch all exceptions and return as error
            error_msg = f"{type(e).__name__}: {str(e)}"
            sys.stderr.write(f"Error handling request: {error_msg}\n")
            sys.stderr.flush()
            return JSONRPCResponse(id=request.id, error=error_msg)

    async def run(self) -> None:
        """
        Main message loop.

        Reads messages from stdin, dispatches to handlers, sends responses.
        Runs until EOF or shutdown message.
        """
        self.running = True
        sys.stderr.write("Bridge started, waiting for messages...\n")
        sys.stderr.flush()

        while self.running:
            message_data = self.read_message()

            if message_data is None:
                # EOF or error
                break

            # Check for shutdown signal
            if message_data.get("method") == "shutdown":
                sys.stderr.write("Received shutdown signal\n")
                sys.stderr.flush()
                self.running = False
                self.send_response(JSONRPCResponse(id=message_data.get("id", ""), result="ok"))
                break

            # Parse as request
            try:
                request = JSONRPCRequest.from_dict(message_data)
                response = await self.handle_request(request)
                self.send_response(response)
            except Exception as e:
                error_msg = f"Failed to process message: {e}"
                sys.stderr.write(f"{error_msg}\n")
                sys.stderr.flush()
                self.send_error(message_data.get("id", "unknown"), error_msg)

        sys.stderr.write("Bridge shutdown complete\n")
        sys.stderr.flush()

    def stop(self) -> None:
        """Stop the message loop."""
        self.running = False
