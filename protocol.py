from enum import Enum

from constants import Tag


class StageName(str, Enum):
    WAITING = "Waiting"
    GUARD = "GuardStage"
    WEREWOLF = "WereWolfStage"
    WITCH = "WitchStage"
    SEER = "SeerStage"
    HUNTER = "HunterStage"
    WOLF_KING = "WolfKingStage"
    SHERIFF_ELECTION = "SheriffElectionStage"
    SHERIFF_VOTE = "SheriffVoteStage"
    SHERIFF_SPEECH = "SheriffSpeechStage"
    SHERIFF_TRANSFER = "SheriffTransferStage"
    TESTAMENT = "TestamentStage"
    DISCUSSION = "DiscussionStage"
    ELIMINATION_VOTE = "EliminationVoteStage"
    DAY = "DayStage"


class MessageType(str, Enum):
    CHAT = "chat"
    END_SPEECH = "end_speech"
    VOTE = "vote"
    DETONATE = "detonate"


def stage_name(stage):
    if isinstance(stage, StageName):
        return stage.value
    if isinstance(stage, str):
        return stage
    return stage.__name__ if stage else StageName.WAITING.value


def stage_kind(stage):
    name = stage_name(stage)
    try:
        return StageName(name)
    except ValueError:
        return None


class ProtocolPermissions:
    SPEECH_STAGES = {
        StageName.DISCUSSION,
        StageName.SHERIFF_SPEECH,
        StageName.TESTAMENT,
    }
    DETONATION_STAGES = {
        StageName.DAY,
        StageName.DISCUSSION,
        StageName.SHERIFF_ELECTION,
        StageName.SHERIFF_SPEECH,
    }
    SHOOTING_STAGES = {
        StageName.HUNTER,
        StageName.WOLF_KING,
    }

    @classmethod
    def can_send_while_dead(cls, state, player_id):
        kind = stage_kind(state.current_stage)
        return (
            kind in cls.SHOOTING_STAGES
            or player_id in state.players_with_testament
            or player_id == state.current_speaker
            or player_id in state.active_voters
        )

    @classmethod
    def can_chat(cls, state, player_id):
        kind = stage_kind(state.current_stage)
        if kind in cls.SPEECH_STAGES:
            return player_id == state.current_speaker
        return True

    @classmethod
    def can_end_speech(cls, state, player_id):
        return (
            stage_kind(state.current_stage) in cls.SPEECH_STAGES
            and player_id == state.current_speaker
        )

    @classmethod
    def can_detonate(cls, state, player_id, player_tags):
        kind = stage_kind(state.current_stage)
        return (
            kind in cls.DETONATION_STAGES
            and Tag.ALIVE in player_tags
            and (Tag.WEREWOLF in player_tags or Tag.WOLFKING in player_tags)
        )
