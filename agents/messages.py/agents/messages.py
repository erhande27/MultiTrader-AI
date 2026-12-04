
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional
import uuid

@dataclass
class AgentMessage:
    sender: str
    receiver: str
    message_type: str
    content: dict
    proposal_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    timestamp: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    approved: Optional[bool] = None

    def to_dict(self):
        return {
            "proposal_id": self.proposal_id,
            "sender": self.sender,
            "receiver": self.receiver,
            "message_type": self.message_type,
            "content": self.content,
            "timestamp": self.timestamp,
            "approved": self.approved
        }
      
