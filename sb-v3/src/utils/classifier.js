import { Bell, BookOpen, Bug, CircleCheck, Lightbulb } from "lucide-react";

export const TYPE_META = {
  Idea: { label: "Ideas", Icon: Lightbulb },
  Task: { label: "Tasks", Icon: CircleCheck },
  Reminder: { label: "Reminders", Icon: Bell },
  Research: { label: "Research", Icon: BookOpen },
  Bug: { label: "Bugs", Icon: Bug },
};

export const NOTE_TYPES = Object.keys(TYPE_META);
