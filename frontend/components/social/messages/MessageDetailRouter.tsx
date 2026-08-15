/**
 * Messages 2.1 — Detail router.
 *
 * Picks the correct detail overlay based on `getMessageDetailMode(msg)`:
 *  - conversation → chat-style overlay with quick replies
 *  - proposal     → formal industry offer view
 *  - alert        → simple informational sheet
 *
 * The ContractModal is a separate overlay layered on top of the proposal
 * when the player taps "Ver contrato".
 */
import { getMessageDetailMode, isTerminalStatus } from "./messageUtils";
import { ConversationDetail } from "./ConversationDetail";
import { ProposalDetail } from "./ProposalDetail";
import { AlertDetail } from "./AlertDetail";
import { ContractModal } from "./ContractModal";

interface Props {
  msg: any;
  artist?: any;
  chatBubbles: any[];
  actionBusy: string | null;
  actionErr: string | null;
  contractOpen: boolean;
  onCloseContract: () => void;
  onClose: () => void;
  onAction: (action: string, payload?: Record<string, unknown>) => void;
}

export function MessageDetailRouter(props: Props) {
  const { msg, contractOpen, onCloseContract } = props;
  const mode = getMessageDetailMode(msg);
  const terminal = isTerminalStatus(msg?.status);
  return (
    <>
      {mode === "conversation" && <ConversationDetail {...props} />}
      {mode === "proposal" && <ProposalDetail {...props} />}
      {mode === "alert" && <AlertDetail {...props} />}
      {contractOpen && (
        <ContractModal
          msg={msg}
          artist={props.artist}
          onClose={onCloseContract}
          onAction={props.onAction}
          actionBusy={props.actionBusy}
          disabled={terminal || !!msg?.expired}
        />
      )}
    </>
  );
}
